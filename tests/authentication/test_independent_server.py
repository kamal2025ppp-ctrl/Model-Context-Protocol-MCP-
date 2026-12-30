"""Official client over actual loopback HTTP to the bundled server and OPA."""

import asyncio
import json
import os
import platform
import shutil
import socket
import sqlite3
import sys
from contextlib import closing, contextmanager
from math import ceil
from pathlib import Path
from statistics import median
from threading import Thread
from time import monotonic, perf_counter, sleep

import httpx
import psutil
import pytest
import uvicorn
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from test_policy_engine import add_security, operation, policy

from ai_agent.engine import Agent
from ai_agent.providers import HttpProvider
from app.main import create_app
from app.policy_engine.opa import OpaEngine
from app.services import agents
from mcp_client.client import connect

PREFIX = "/api/v1"
BINDINGS = {
    "read_record": ("read", "record_id"),
    "search_records": ("read", "workspace_id"),
    "create_record": ("write", "record_id"),
    "update_record": ("write", "record_id"),
    "delete_record": ("write", "record_id"),
    "get_statistics": ("read", "workspace_id"),
    "generate_report": ("read", "workspace_id"),
}


@contextmanager
def live_gateway(auth_path, profile):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"http://127.0.0.1:{sock.getsockname()[1]}"
        app = create_app(auth_path, origin, profile)
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 15
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.05)
            assert server.started
            with httpx.Client(base_url=origin, timeout=30, trust_env=False) as client:
                yield client, origin
        finally:
            server.should_exit = True
            thread.join(timeout=20)
            assert not thread.is_alive()


def login(client, origin, username="admin"):
    response = client.post(
        PREFIX + "/auth/login",
        headers={"Origin": origin},
        json={"username": username, "password": "local-test-password-123"},
    )
    assert response.status_code == 200, response.text
    return {"Origin": origin, "X-CSRF-Token": client.cookies["sentinel_csrf"]}


def sampled_tree_mib():
    """RSS sum of the test/gateway process and currently observable descendants."""
    root = psutil.Process()
    total = 0
    for process in [root, *root.children(recursive=True)]:
        try:
            total += process.memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return total / (1024**2)


async def measure_calls(operation, concurrency, samples):
    # Warm both paths before measuring. No writes are included.
    await operation()
    values = []
    peak = sampled_tree_mib()
    psutil.cpu_percent(interval=None)

    async def timed():
        start = perf_counter()
        await operation()
        return (perf_counter() - start) * 1000

    started = perf_counter()
    for _ in range(samples // concurrency):
        values.extend(await asyncio.gather(*(timed() for _ in range(concurrency))))
        peak = max(peak, sampled_tree_mib())
    elapsed = perf_counter() - started
    cpu = psutil.cpu_percent(interval=None)
    values.sort()
    return {
        "samples": len(values),
        "concurrency": concurrency,
        "median_ms": round(median(values), 3),
        "p95_ms": round(values[ceil(len(values) * 0.95) - 1], 3),
        "max_ms": round(values[-1], 3),
        "throughput_per_second_including_sampling": round(len(values) / elapsed, 3),
        "sampled_tree_peak_rss_mib": round(peak, 3),
        "host_cpu_percent": cpu,
    }


async def benchmark_independent(script, protected):
    """Compare actual read-only calls against the same isolated SQLite dataset."""
    measurements = {}
    parameters = StdioServerParameters(
        command=sys.executable, args=["-I", str(script)], cwd=str(script.parent)
    )
    with open(os.devnull, "w", encoding="utf-8") as stderr:
        async with stdio_client(parameters, errlog=stderr) as (reader, writer):
            async with ClientSession(reader, writer) as direct:
                initialized = await direct.initialize()
                assert initialized.protocolVersion == "2025-11-25"

                async def read_direct():
                    result = await direct.call_tool("read_record", {"record_id": "F001"})
                    assert not result.isError
                    assert result.structuredContent == {
                        "record_id": "F001",
                        "value": "Inspection complete",
                    }

                for concurrency in (1, 5):
                    measurements[str(concurrency)] = {
                        "direct_stdio": await measure_calls(read_direct, concurrency, 20)
                    }
    for concurrency in (1, 5):
        pair = measurements[str(concurrency)]
        pair["protected_http"] = await measure_calls(protected, concurrency, 20)
        pair["p95_difference_ms"] = round(
            pair["protected_http"]["p95_ms"] - pair["direct_stdio"]["p95_ms"], 3
        )

    report = {
        "revision": os.environ.get("GITHUB_SHA", "local"),
        "os": platform.platform(),
        "python": platform.python_version(),
        "logical_cpu_count": psutil.cpu_count(),
        "host_ram_mib": round(psutil.virtual_memory().total / (1024**2), 1),
        "tool": "read_record",
        "measurements": measurements,
        "scope": (
            "Warm local read-only calls, direct stdio vs protected HTTP plus stdio. "
            "Gateway stays running in both phases. RSS is sampled across the shared "
            "test/gateway tree at batch boundaries; transient processes may be missed. "
            "CPU is host-wide utilization, not exclusive Sentinel utilization."
        ),
    }
    print("SENTINEL_INDEPENDENT_BENCHMARK " + json.dumps(report, sort_keys=True))
    destination = os.environ.get("MCP_SENTINEL_BENCHMARK_OUTPUT")
    if destination:
        output = Path(destination)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def test_independent_server(auth_path, auth_db, tmp_path, monkeypatch):
    monkeypatch.delenv("MCP_SENTINEL_AUTO_CONTAIN", raising=False)
    root = Path(__file__).resolve().parents[2] / "mcp_servers" / "independent"
    if OpaEngine().executable is None:
        if os.environ.get("MCP_SENTINEL_REQUIRE_OPA") == "1":
            pytest.fail("OPA is required in CI")
        pytest.skip("Install OPA to run the real integration test")
    isolated = tmp_path / "tool-server"
    isolated.mkdir()
    shutil.copytree(
        root / "tool_server",
        isolated / "tool_server",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    script = isolated / "server.py"
    shutil.copy2(root / "server.py", script)
    profile = tmp_path / "profiles.json"
    profile.write_text(
        json.dumps({"independent_tools": {"executable": sys.executable, "script": str(script)}}),
        encoding="utf-8",
    )
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Independent integration agent", owner)
    token = agents.issue(auth_db, owner, agent["id"])["credential"]
    restricted = agents.create_agent(auth_db, owner, "Unprivileged integration agent", owner)
    restricted_token = agents.issue(auth_db, owner, restricted["id"])["credential"]
    with live_gateway(auth_path, profile) as (client, origin):
        unauthenticated = client.post("/mcp", json={})
        assert unauthenticated.status_code == 401
        invalid = client.post("/mcp", headers={"Authorization": "Bearer invalid"}, json={})
        assert invalid.status_code == 401
        h = login(client, origin)
        add_security(client, h)
        response = client.post(
            PREFIX + "/users",
            headers=h,
            json={
                "username": "approver",
                "display_name": "Approval reviewer",
                "password": "local-test-password-123",
                "role": "APPROVER",
            },
        )
        assert response.status_code == 201, response.text
        response = client.post(
            PREFIX + "/servers",
            headers=h,
            json={"name": "Independent tools", "profile_key": "independent_tools"},
        )
        assert response.status_code == 201, response.text
        sid = response.json()["id"]
        response = client.post(f"{PREFIX}/servers/{sid}/connect", headers=h)
        assert response.status_code == 200, response.text
        h = login(client, origin, "security")
        response = client.post(f"{PREFIX}/servers/{sid}/discover", headers=h)
        assert response.status_code == 200, response.text
        tools = {t["name"]: t for t in client.get(PREFIX + "/tools").json()["items"]}
        assert set(tools) == set(BINDINGS)
        rules = []
        for name, (action, arg) in BINDINGS.items():
            tool = tools[name]
            version = client.get(f"{PREFIX}/tools/{tool['id']}/definitions").json()["items"][0]
            response = client.post(
                f"{PREFIX}/definitions/{version['id']}/approve",
                headers=h,
                json={
                    "expected_hash": version["definition_hash"],
                    "note": "Isolated integration review",
                    "binding": {"action": action, "resource_argument": arg},
                },
            )
            assert response.status_code == 200, response.text
            if name != "delete_record":
                rules.append(
                    {
                        "agent_id": agent["id"],
                        "tool_name": tool["public_name"],
                        "definition_hash": version["definition_hash"],
                        "action": action,
                        "resource": (
                            "T001"
                            if name == "create_record"
                            else "F001"
                            if arg == "record_id"
                            else "LAB001"
                        ),
                        "effect": "REQUIRE_APPROVAL" if name == "update_record" else "ALLOW",
                    }
                )
        read_rule = next(
            rule for rule in rules if rule["tool_name"] == tools["read_record"]["public_name"]
        )
        rules.append({**read_rule, "resource": "T001"})
        draft = policy(client, h, rules)
        response = operation(client, h, draft, "activate")
        assert response.status_code == 200, response.text

        async def exercise():
            async with connect(origin + "/mcp", token) as mcp:
                visible = await mcp.list_tools()
                assert {item["name"] for item in visible} == {
                    tool["public_name"] for name, tool in tools.items() if name != "delete_record"
                }
                async with connect(origin + "/mcp", restricted_token) as unprivileged:
                    assert await unprivileged.list_tools() == []
                    denied = await unprivileged.call(
                        tools["read_record"]["public_name"], {"record_id": "F001"}
                    )
                    assert denied["_meta"]["sentinelDecision"] == "DENY"

                async def call(name, args, approval_id=None):
                    return await mcp.call(tools[name]["public_name"], args, approval_id)

                def denied_without_dispatch(result, reason):
                    assert result["isError"], result
                    assert result["_meta"]["sentinelDecision"] == "DENY", result
                    assert result["content"][0]["text"] == reason, result
                    row = auth_db.execute(
                        "SELECT execution_status FROM tool_calls WHERE id=?",
                        (result["_meta"]["sentinelCallId"],),
                    ).fetchone()
                    assert row[0] == "NOT_SENT"

                denied_without_dispatch(
                    await call("read_record", {"record_id": 1}), "INVALID_SCHEMA"
                )
                denied_without_dispatch(
                    await call("read_record", {"record_id": "F003"}), "POLICY_DENY"
                )
                result = await call("read_record", {"record_id": "F001"})
                assert not result["isError"], result
                assert result["structuredContent"]["value"] == "Inspection complete"

                async def protected_read():
                    result = await call("read_record", {"record_id": "F001"})
                    assert not result["isError"], result
                    assert result["structuredContent"] == {
                        "record_id": "F001",
                        "value": "Inspection complete",
                    }

                if os.environ.get("MCP_SENTINEL_BENCHMARK_OUTPUT"):
                    await benchmark_independent(script, protected_read)
                for name in ("get_statistics", "generate_report"):
                    result = await call(name, {"workspace_id": "LAB001"})
                    assert not result["isError"], result
                    assert result["structuredContent"]["record_count"] == 3
                created = {"record_id": "T001", "value": "Synthetic test record"}
                result = await call("create_record", created)
                assert not result["isError"], result
                assert result["structuredContent"] == created
                found = await call(
                    "search_records", {"workspace_id": "LAB001", "query": "Synthetic test record"}
                )
                assert found["structuredContent"]["items"] == [created]
                denied_without_dispatch(
                    await call("delete_record", {"record_id": "F001"}), "POLICY_DENY"
                )
                unchanged = await call("read_record", {"record_id": "F001"})
                assert unchanged["structuredContent"]["value"] == "Inspection complete"
                args = {"record_id": "F001", "value": "Approved change"}
                pending = await call("update_record", args)
                assert pending["_meta"]["sentinelDecision"] == "REQUIRE_APPROVAL", pending
                unchanged = await call("read_record", {"record_id": "F001"})
                assert unchanged["structuredContent"]["value"] == "Inspection complete"
                approval_id = pending["_meta"]["sentinelApprovalId"]
                reviewer = login(client, origin, "approver")
                response = client.post(
                    f"{PREFIX}/approvals/{approval_id}/approve",
                    headers=reviewer,
                    json={"note": "Reviewed synthetic update"},
                )
                assert response.status_code == 200, response.text
                changed = {**args, "value": "Different synthetic value"}
                denied_without_dispatch(
                    await call("update_record", changed, approval_id), "APPROVAL_CONTEXT_CHANGED"
                )
                result = await call("update_record", args, approval_id)
                assert not result["isError"], result
                assert result["structuredContent"] == args
                replay = await call("update_record", args, approval_id)
                assert replay["_meta"]["sentinelDecision"] == "DENY"
                updated = await call("read_record", {"record_id": "F001"})
                assert updated["structuredContent"] == args

                rejected_args = {**args, "value": "Rejected synthetic update"}
                request = await call("update_record", rejected_args)
                rejected_id = request["_meta"]["sentinelApprovalId"]
                response = client.post(
                    f"{PREFIX}/approvals/{rejected_id}/reject",
                    headers=reviewer,
                    json={"note": "Synthetic rejection"},
                )
                assert response.status_code == 200, response.text
                denied_without_dispatch(
                    await call("update_record", rejected_args, rejected_id), "APPROVAL_REJECTED"
                )
                unchanged = await call("read_record", {"record_id": "F001"})
                assert unchanged["structuredContent"] == args

                # Seed inert test markers directly in the disposable tool database.
                # No real secrets or instructions are used; do not alter live data.
                tool_db = isolated / "data" / "tool_server.sqlite3"
                for marker, reason in (
                    ("password=synthetic-fixture", "RESPONSE_SENSITIVE_DATA"),
                    ("system prompt", "RESPONSE_SUSPICIOUS_CONTENT"),
                ):
                    with closing(sqlite3.connect(tool_db)) as db, db:
                        db.execute("UPDATE records SET value=? WHERE record_id='T001'", (marker,))
                    blocked = await call("read_record", {"record_id": "T001"})
                    assert blocked["isError"], blocked
                    assert blocked["_meta"]["sentinelResponseStatus"] == "BLOCKED"
                    assert blocked["content"][0]["text"] == reason
                    assert "structuredContent" not in blocked
                    assert marker not in json.dumps(blocked)

                # Offline provider HTTP contract, real SDK client, gateway, OPA and stdio.
                # No external service or real API credential is used in CI.
                async def agent_task(name, arguments, task):
                    requests = []

                    def provider_response(request):
                        body = json.loads(request.content)
                        assert token not in request.content.decode()
                        assert request.url.host == "api.openai.com"
                        requests.append(body)
                        if len(requests) == 1:
                            public_name = tools[name]["public_name"]
                            matches = [
                                item["function"]["name"]
                                for item in body["tools"]
                                if item["function"]["description"].startswith(public_name + ": ")
                            ]
                            assert len(matches) == 1
                            message = {
                                "role": "assistant",
                                "content": None,
                                "tool_calls": [
                                    {
                                        "type": "function",
                                        "id": "call_fixture",
                                        "function": {
                                            "name": matches[0],
                                            "arguments": json.dumps(arguments),
                                        },
                                    }
                                ],
                            }
                            finish = "tool_calls"
                        else:
                            assert body["messages"][-1]["role"] == "tool"
                            receipt = json.loads(body["messages"][-1]["content"])
                            assert receipt == {"status": "succeeded", "result_withheld": True}
                            message = {"role": "assistant", "content": "Synthetic model answer"}
                            finish = "stop"
                        return httpx.Response(
                            200, json={"choices": [{"message": message, "finish_reason": finish}]}
                        )

                    provider = HttpProvider(
                        "openai",
                        "offline-tool-model",
                        "synthetic-provider-key",
                        protected=(token,),
                        transport=httpx.MockTransport(provider_response),
                    )
                    agent = Agent(mcp, provider, protected=(token, "synthetic-provider-key"))
                    outcome = await agent.run(task)
                    return agent, outcome, requests

                _, outcome, requests = await agent_task(
                    "read_record", {"record_id": "F001"}, "Read synthetic record."
                )
                assert outcome.status == "ANSWER"
                assert outcome.completed_calls == 1
                assert len(requests) == 2
                _, outcome, requests = await agent_task(
                    "read_record", {"record_id": "F003"}, "Read unauthorized synthetic record."
                )
                assert outcome.status == "DENIED"
                assert len(requests) == 1
                assert (
                    auth_db.execute(
                        "SELECT execution_status FROM tool_calls WHERE id=?", (outcome.call_id,)
                    ).fetchone()[0]
                    == "NOT_SENT"
                )
                _, outcome, requests = await agent_task(
                    "read_record", {"record_id": "T001"}, "Read blocked synthetic record."
                )
                assert outcome.status == "RESPONSE_BLOCKED"
                assert len(requests) == 1
                agent_args = {"record_id": "F001", "value": "Agent approved change"}
                agent, outcome, requests = await agent_task(
                    "update_record", agent_args, "Update synthetic record."
                )
                assert outcome.status == "REQUIRE_APPROVAL"
                assert len(requests) == 1
                assert (await call("read_record", {"record_id": "F001"}))[
                    "structuredContent"
                ] == args
                response = client.post(
                    f"{PREFIX}/approvals/{outcome.approval_id}/approve",
                    headers=reviewer,
                    json={"note": "Reviewed agent request"},
                )
                assert response.status_code == 200, response.text
                answer = await agent.resume()
                assert answer.status == "ANSWER"
                assert answer.completed_calls == 1
                assert len(requests) == 2
                assert (await call("read_record", {"record_id": "F001"}))[
                    "structuredContent"
                ] == agent_args
                assert (await agent.resume()).status == "NO_PENDING_REQUEST"

                # Disable the active policy through the real authorized management API.
                security = login(client, origin, "security")
                response = operation(client, security, draft, "deactivate")
                assert response.status_code == 200, response.text
                assert await mcp.list_tools() == []
                denied_without_dispatch(
                    await call("read_record", {"record_id": "F001"}), "POLICY_UNAVAILABLE"
                )

        asyncio.run(asyncio.wait_for(exercise(), timeout=180))
        denied = auth_db.execute("SELECT count(*) FROM tool_calls WHERE decision='DENY'")
        assert denied.fetchone()[0] >= 7
        logged = auth_db.execute("SELECT count(*) FROM audit_logs WHERE call_id IS NOT NULL")
        assert logged.fetchone()[0] >= 5

    # Restart both gateway and stdio child against the same databases.
    with live_gateway(auth_path, profile) as (client, origin):
        admin = login(client, origin)
        response = client.post(f"{PREFIX}/servers/{sid}/connect", headers=admin)
        assert response.status_code == 200, response.text
        security = login(client, origin, "security")
        response = operation(client, security, draft, "rollback")
        assert response.status_code == 200, response.text

        async def verify_persistence():
            async with connect(origin + "/mcp", token) as mcp:
                result = await mcp.call(tools["read_record"]["public_name"], {"record_id": "F001"})
                assert not result["isError"], result
                assert result["structuredContent"] == {
                    "record_id": "F001",
                    "value": "Agent approved change",
                }

        asyncio.run(asyncio.wait_for(verify_persistence(), timeout=30))

        # Enable containment only after the normal integration scenario.
        monkeypatch.setenv("MCP_SENTINEL_AUTO_CONTAIN", "1")
        admin = login(client, origin)
        response = client.post(
            PREFIX + "/agents",
            headers=admin,
            json={"name": "Containment test agent", "owner_id": owner},
        )
        assert response.status_code == 201, response.text
        target = response.json()["id"]
        response = client.post(f"{PREFIX}/agents/{target}/credentials", headers=admin)
        assert response.status_code == 200, response.text
        target_token = response.json()["credential"]

        async def exercise_containment():
            async with connect(origin + "/mcp", target_token) as mcp:
                for _ in range(5):
                    result = await mcp.call(
                        tools["read_record"]["public_name"], {"record_id": "F003"}
                    )
                    assert result["_meta"]["sentinelDecision"] == "DENY"
                    assert result["isError"]

        asyncio.run(asyncio.wait_for(exercise_containment(), timeout=30))
        response = client.get(f"{PREFIX}/agents/{target}")
        assert response.status_code == 200, response.text
        assert response.json()["is_active"] is False
        assert response.json()["credential_valid"] is False
        response = client.post("/mcp", headers={"Authorization": f"Bearer {target_token}"}, json={})
        assert response.status_code == 401
        audit_count = auth_db.execute(
            "SELECT count(*) FROM audit_logs WHERE agent_id=? AND event_code='AUTO_AGENT_CONTAINED'",
            (target,),
        ).fetchone()[0]
        event_count = auth_db.execute(
            "SELECT count(*) FROM security_events WHERE event_type='AUTO_AGENT_CONTAINED'"
        ).fetchone()[0]
        assert audit_count == 1
        assert event_count == 1
