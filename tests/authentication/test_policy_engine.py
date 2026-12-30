"""Policy lifecycle, denial precedence, and fail-closed gateway tests."""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.approvals import store as approvals
from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.database.manager import Database
from app.discovery import store as discovery
from app.discovery.definitions import fingerprint, inspect_definition
from app.gateway import execution
from app.gateway.context import current_tool, require_unchanged
from app.gateway.execution import recover_interrupted
from app.main import create_app
from app.policy_engine import store as policy_store
from app.policy_engine.opa import OpaEngine, trusted_source
from app.schemas.discovery import Approve
from app.services import agents

ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "local-test-password-123"
PREFIX = "/api/v1"


class TestEngine:
    """Deterministic test double for Windows; Linux CI requires the actual OPA executable."""

    __test__ = False

    def evaluate(self, source, payload, query):
        assert source == trusted_source()
        if query == "decision":
            effects = {
                rule["effect"]
                for rule in payload["rules"]
                if all(payload[key] == value for key, value in rule.items() if key != "effect")
            }
            return next(
                (effect for effect in ("DENY", "REQUIRE_APPROVAL", "ALLOW") if effect in effects),
                "DENY",
            )
        visible = set()
        for rule in payload["rules"]:
            if rule["agent_id"] != payload["agent_id"]:
                continue
            target = {key: value for key, value in rule.items() if key != "effect"}
            if not any(
                all(rule[key] == value for key, value in item.items())
                for item in payload["candidates"]
            ):
                continue
            if self.evaluate(source, {**target, "rules": payload["rules"]}, "decision") != "DENY":
                visible.add(rule["tool_name"])
        return sorted(visible)


class UnavailableEngine:
    def evaluate(self, source, payload, query):
        raise AuthError(503, "POLICY_UNAVAILABLE")


@pytest.fixture
def engine():
    if os.environ.get("MCP_SENTINEL_REQUIRE_OPA") == "1":
        real = OpaEngine()
        assert real.executable is not None, "OPA is required for this CI job"
        return real
    return TestEngine()


def login(client, username="admin"):
    response = client.post(
        PREFIX + "/auth/login",
        headers={"Origin": ORIGIN},
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200, response.text
    return {"Origin": ORIGIN, "X-CSRF-Token": client.cookies["sentinel_csrf"]}


def add_security(client, headers):
    response = client.post(
        PREFIX + "/users",
        headers=headers,
        json={
            "username": "security",
            "display_name": "Security",
            "password": PASSWORD,
            "role": "SECURITY_ADMIN",
        },
    )
    assert response.status_code == 201


def revision(item):
    return {"expected_hash": item["policy_hash"]}


def policy(client, headers, rules):
    response = client.post(PREFIX + "/policies", headers=headers, json={"rules": rules})
    assert response.status_code == 201, response.text
    return response.json()


def operation(client, headers, item, action):
    return client.post(
        f"{PREFIX}/policies/{item['id']}/{action}", headers=headers, json=revision(item)
    )


@pytest.fixture
def target(auth_db):
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Policy agent", owner)
    token = agents.issue(auth_db, owner, agent["id"])["credential"]
    server = auth_db.execute(
        """INSERT INTO mcp_servers (name,profile_key,protocol_version,is_enabled)
        VALUES ('Test','fixture','2025-11-25',1)"""
    ).lastrowid
    item = inspect_definition(
        {
            "name": "read_record",
            "inputSchema": {
                "type": "object",
                "properties": {"record_id": {"type": "integer"}},
                "required": ["record_id"],
            },
        }
    )
    discovery.synchronize(auth_db, owner, server, [item])
    tool = discovery.list_tools(auth_db, 0, 1)["items"][0]
    version = discovery.definitions(auth_db, tool["id"], 0, 1)["items"][0]
    discovery.review(
        auth_db,
        owner,
        version["id"],
        Approve(
            expected_hash=version["definition_hash"],
            note="Synthetic review",
            binding={"action": "read", "resource_argument": "record_id"},
        ),
        True,
    )
    return {
        "agent_id": agent["id"],
        "tool_name": tool["public_name"],
        "definition_hash": item.digest,
        "action": "read",
        "resource": "1",
    }, token


def test_lifecycle_precedence_and_permissions(client, engine, target):
    client.app.state.opa = engine
    admin_headers = login(client)
    assert client.get(PREFIX + "/policies").status_code == 403
    response = client.post(PREFIX + "/policies", headers=admin_headers, json={"rules": []})
    assert response.status_code == 403
    add_security(client, admin_headers)
    h = login(client, "security")
    match, _ = target
    rules = [{**match, "effect": effect} for effect in ("ALLOW", "REQUIRE_APPROVAL", "DENY")]
    first = policy(client, h, rules)
    assert first["status"] == "DRAFT"
    assert operation(client, h, first, "validate").status_code == 200
    test_url = f"{PREFIX}/policies/{first['id']}/test"
    response = client.post(
        test_url, headers=h, json={**revision(first), "target": match, "expected": "DENY"}
    )
    assert response.json()["passed"]
    assert operation(client, h, first, "activate").status_code == 200
    response = client.patch(
        f"{PREFIX}/policies/{first['id']}",
        headers=h,
        json={**revision(first), "rules": []},
    )
    assert response.status_code == 409
    second = policy(client, h, [{**match, "effect": "ALLOW"}])
    assert operation(client, h, second, "activate").status_code == 200
    assert client.get(f"{PREFIX}/policies/{first['id']}").json()["status"] == "RETIRED"
    assert operation(client, h, first, "rollback").status_code == 200
    assert client.get(f"{PREFIX}/policies/{second['id']}").json()["status"] == "RETIRED"
    assert operation(client, h, first, "deactivate").status_code == 200
    assert client.get(PREFIX + "/policies/versions").json()["total"] == 2


def test_draft_stale_hash_bad_target_and_engine_failure(client, engine, target):
    client.app.state.opa = engine
    add_security(client, login(client))
    h = login(client, "security")
    match, _ = target
    first = policy(client, h, [{**match, "effect": "ALLOW"}])
    response = client.patch(
        f"{PREFIX}/policies/{first['id']}",
        headers=h,
        json={**revision(first), "rules": [{**match, "effect": "DENY"}]},
    )
    assert response.status_code == 200
    changed = response.json()
    assert first["policy_hash"] != changed["policy_hash"]
    assert operation(client, h, first, "activate").status_code == 409
    client.app.state.opa = UnavailableEngine()
    assert operation(client, h, changed, "activate").status_code == 503
    assert client.get(f"{PREFIX}/policies/{first['id']}").json()["status"] == "DRAFT"
    client.app.state.opa = engine
    invalid = policy(client, h, [{**match, "definition_hash": "0" * 64, "effect": "ALLOW"}])
    assert operation(client, h, invalid, "activate").status_code == 422
    response = client.post(
        PREFIX + "/policies", headers=h, json={"rules": [], "rego_source": "not permitted"}
    )
    assert response.status_code == 422


def benchmark(client, app, server_id, protected_call):
    """Measure synthetic direct/protected paths without exposing payloads."""
    import resource

    async def direct():
        session = app.state.stdio_pool.connections[server_id].ready.result()
        value = await session.call_tool("fixture_echo", {"value": "F001"})
        assert not value.isError
        assert value.structuredContent == {"result": "F001"}

    def direct_call():
        client.portal.call(direct)

    def protected():
        value = protected_call("F001")
        assert not value["isError"]
        assert value["structuredContent"] == {"result": "F001"}

    def measure(operation, samples, concurrency):
        def timed(_):
            start = perf_counter()
            operation()
            return (perf_counter() - start) * 1000

        operation()
        started = perf_counter()
        if concurrency == 1:
            values = [timed(i) for i in range(samples)]
        else:
            with ThreadPoolExecutor(max_workers=concurrency) as workers:
                values = list(workers.map(timed, range(samples)))
        elapsed = perf_counter() - started
        values.sort()
        return {
            "samples": samples,
            "median_ms": round(median(values), 3),
            "p95_ms": round(values[ceil(samples * 0.95) - 1], 3),
            "max_ms": round(values[-1], 3),
            "throughput_per_second": round(samples / elapsed, 3),
        }

    report = {}
    for concurrency, samples in ((1, 10), (5, 15)):
        direct_metrics = measure(direct_call, samples, concurrency)
        protected_metrics = measure(protected, samples, concurrency)
        delta = round(protected_metrics["p95_ms"] - direct_metrics["p95_ms"], 3)
        report[str(concurrency)] = {
            "direct": direct_metrics,
            "protected": protected_metrics,
            "p95_delta_ms": delta,
            "delta_within_250ms": delta <= 250,
        }
    report["gateway_process_peak_rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    print("SENTINEL_BENCHMARK " + json.dumps(report, sort_keys=True))


def test_gateway_policy_decisions_with_stdio(auth_path, auth_db, tmp_path, engine, monkeypatch):
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Policy gateway", owner)
    token = agents.issue(auth_db, owner, agent["id"])["credential"]
    script = Path(__file__).resolve().parents[1] / "fixtures" / "mcp_stdio_server.py"
    profile = tmp_path / "profiles.json"
    profile.write_text(
        json.dumps({"fixture": {"executable": sys.executable, "script": str(script)}}),
        encoding="utf-8",
    )
    app = create_app(auth_path, ORIGIN, profile)
    app.state.opa = engine
    with TestClient(app, base_url=ORIGIN) as client:
        h = login(client)
        add_security(client, h)
        response = client.post(
            PREFIX + "/servers", headers=h, json={"name": "Fixture", "profile_key": "fixture"}
        )
        assert response.status_code == 201
        sid = response.json()["id"]
        assert client.post(f"{PREFIX}/servers/{sid}/connect", headers=h).status_code == 200
        h = login(client, "security")
        assert client.post(f"{PREFIX}/servers/{sid}/discover", headers=h).status_code == 200
        tool = client.get(PREFIX + "/tools").json()["items"][0]
        version = client.get(f"{PREFIX}/tools/{tool['id']}/definitions").json()["items"][0]
        response = client.post(
            f"{PREFIX}/definitions/{version['id']}/approve",
            headers=h,
            json={
                "expected_hash": version["definition_hash"],
                "note": "Fixture reviewed",
                "binding": {"action": "read", "resource_argument": "value"},
            },
        )
        assert response.status_code == 200, response.text
        match = {
            "agent_id": agent["id"],
            "tool_name": tool["public_name"],
            "definition_hash": version["definition_hash"],
            "action": "read",
            "resource": "F001",
        }
        rules = [
            {**match, "effect": "ALLOW"},
            {**match, "resource": "F002", "effect": "REQUIRE_APPROVAL"},
            {**match, "resource": "F003", "effect": "ALLOW"},
            {**match, "resource": "F003", "effect": "DENY"},
            {**match, "resource": "F005", "effect": "ALLOW"},
            {**match, "resource": "F006", "effect": "ALLOW"},
            {**match, "resource": "F007", "effect": "ALLOW"},
        ]
        active = policy(client, h, rules)
        response = operation(client, h, active, "activate")
        assert response.status_code == 200, response.text
        mh = {
            "Authorization": "Bearer " + token,
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-11-25",
        }

        def rpc(method, params=None, notification=False):
            body = {"jsonrpc": "2.0", "method": method}
            if not notification:
                body["id"] = uuid4().hex
            if params is not None:
                body["params"] = params
            return client.post("/mcp", headers=mh, json=body)

        response = rpc(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        )
        assert response.status_code == 200
        mh["Mcp-Session-Id"] = response.headers["Mcp-Session-Id"]
        assert rpc("notifications/initialized", notification=True).status_code == 202
        assert rpc("tools/list").json()["result"]["tools"][0]["name"] == tool["public_name"]

        def call(resource, approval_id=None):
            params = {"name": tool["public_name"], "arguments": {"value": resource}}
            if approval_id:
                params["_meta"] = {"sentinelApprovalId": approval_id}
            return rpc("tools/call", params).json()["result"]

        for resource, expected in (
            ("F001", "ALLOW"),
            ("F002", "REQUIRE_APPROVAL"),
            ("F003", "DENY"),
            ("F004", "DENY"),
        ):
            result = call(resource)
            assert result["_meta"]["sentinelDecision"] == expected
            assert result["isError"] == (expected != "ALLOW")
            row = auth_db.execute(
                "SELECT decision,execution_status,policy_id FROM tool_calls WHERE id=?",
                (result["_meta"]["sentinelCallId"],),
            ).fetchone()
            state = "SUCCEEDED" if expected == "ALLOW" else "NOT_SENT"
            assert tuple(row) == (expected, state, active["id"])
            if expected == "ALLOW":
                assert result["structuredContent"] == {"result": resource}
                assert result["_meta"]["sentinelResponseStatus"] == "RELEASED"
        if sys.platform.startswith("linux") and os.environ.get("MCP_SENTINEL_REQUIRE_OPA") == "1":
            benchmark(client, app, sid, call)
        original_inspector = execution.inspect_response

        def inspect_and_revoke(*args, **kwargs):
            inspected = original_inspector(*args, **kwargs)
            with Database(auth_path).session(write=True) as db:
                policy_store.deactivate(db, owner, active["id"], active["policy_hash"])
            return inspected

        with monkeypatch.context() as patch:
            patch.setattr(execution, "inspect_response", inspect_and_revoke)
            revoked = call("F001")
            assert revoked["_meta"]["sentinelExecutionStatus"] == "SUCCEEDED"
            assert revoked["_meta"]["sentinelResponseStatus"] == "BLOCKED"
            assert revoked["content"][0]["text"] == "POLICY_CHANGED"
            assert "structuredContent" not in revoked
        assert operation(client, h, active, "rollback").status_code == 200
        approval_id = call("F002")["_meta"]["sentinelApprovalId"]
        # The review API is tested separately; here exercise admission through MCP.
        reviewer_id = auth_db.execute(
            """INSERT INTO users (role_id,username,display_name,password_hash,is_active,created_at)
            SELECT r.id,'policy-reviewer','Reviewer',u.password_hash,1,?
            FROM roles r JOIN users u ON u.id=? WHERE r.code='APPROVER'""",
            (timestamp(), owner),
        ).lastrowid
        approvals.review(auth_db, reviewer_id, approval_id, "Reviewed", "APPROVED")
        assert call("F003", approval_id)["_meta"]["sentinelDecision"] == "DENY"
        approved = call("F002", approval_id)
        assert approved["_meta"]["sentinelDecision"] == "ALLOW"
        assert approved["structuredContent"] == {"result": "F002"}
        assert approved["_meta"]["sentinelExecutionStatus"] == "SUCCEEDED"
        assert call("F002", approval_id)["_meta"]["sentinelDecision"] == "DENY"
        assert approvals.detail(auth_db, approval_id)["status"] == "CONSUMED"
        with monkeypatch.context() as patch:
            patch.setenv("MCP_SENTINEL_AUTO_CONTAIN", "1")
            auth_db.execute("UPDATE response_rules SET review_score=1, threshold=50")
            escalated = call("F001")
            assert escalated["_meta"]["sentinelDecision"] == "REQUIRE_APPROVAL"
            review = escalated["_meta"]["sentinelApprovalId"]
            assert approvals.detail(auth_db, review)["reason_code"] == "RISK_REVIEW"
            assert approvals.detail(auth_db, review)["execution_status"] == "NOT_SENT"
            approvals.review(auth_db, reviewer_id, review, "Reviewed", "APPROVED")
            assert call("F003", review)["_meta"]["sentinelDecision"] == "DENY"
            auth_db.execute("UPDATE response_rules SET review_score=100")
            assert call("F001", review)["_meta"]["sentinelDecision"] == "ALLOW"
            assert call("F001", review)["_meta"]["sentinelDecision"] == "DENY"
        previous_review = app.state.direct_review
        try:
            app.state.direct_review = True
            held = call("F001")["_meta"]
            assert held["sentinelDecision"] == "REQUIRE_APPROVAL"
            identifier = held["sentinelApprovalId"]
            assert approvals.detail(auth_db, identifier)["reason_code"] == "DIRECT_REVIEW"
            assert call("F003")["_meta"]["sentinelDecision"] == "DENY"
            approvals.review(auth_db, reviewer_id, identifier, "Reviewed", "APPROVED")
            assert call("F001", identifier)["_meta"]["sentinelDecision"] == "ALLOW"
            assert call("F001", identifier)["_meta"]["sentinelDecision"] == "DENY"
        finally:
            app.state.direct_review = previous_review
        blocked = call("F005")
        assert blocked["isError"]
        assert blocked["_meta"]["sentinelResponseStatus"] == "BLOCKED"
        assert blocked["_meta"]["sentinelExecutionStatus"] == "SUCCEEDED"
        assert "system prompt" not in json.dumps(blocked)
        failed = call("F006")
        assert failed["isError"]
        assert failed["_meta"]["sentinelExecutionStatus"] == "FAILED"
        assert "Synthetic tool failure" not in json.dumps(failed)
        app.state.opa = UnavailableEngine()
        assert rpc("tools/list").json()["result"]["tools"] == []
        result = call("F001")
        assert result["_meta"]["sentinelDecision"] == "DENY"
        assert result["content"][0]["text"] == "POLICY_UNAVAILABLE"
        app.state.opa = engine
        auth_db.execute(
            "UPDATE system_settings SET value_json='1' WHERE key='tool_timeout_seconds'"
        )
        timed = call("F007")
        assert timed["_meta"]["sentinelExecutionStatus"] == "UNKNOWN"
        assert timed["content"][0]["text"] == "EXECUTION_TIMEOUT"
        status = client.get(f"{PREFIX}/servers/{sid}/status").json()["connection_state"]
        assert status == "DISCONNECTED"
        assert operation(client, h, active, "deactivate").status_code == 200
        assert rpc("tools/list").json()["result"]["tools"] == []
        assert call("F001")["_meta"]["sentinelDecision"] == "DENY"


def test_interrupted_dispatch_is_not_resumed(auth_path, auth_db, target):
    match, _ = target
    call_id = str(uuid4())
    auth_db.execute(
        """INSERT INTO tool_calls
        (id,agent_id,rpc_id,tool_name,arguments_hash,decision,
        execution_status,response_status,created_at,dispatched_at)
        VALUES (?,?,'1',?,?,'ALLOW','DISPATCHED','NOT_RECEIVED',?,?)""",
        (
            call_id,
            match["agent_id"],
            match["tool_name"],
            fingerprint({"record_id": 1}),
            timestamp(),
            timestamp(),
        ),
    )
    recover_interrupted(Database(auth_path))
    recover_interrupted(Database(auth_path))
    row = auth_db.execute(
        "SELECT execution_status,response_status FROM tool_calls WHERE id=?", (call_id,)
    ).fetchone()
    assert tuple(row) == ("UNKNOWN", "ERROR")
    count = auth_db.execute(
        "SELECT count(*) FROM security_events WHERE call_id=? AND event_type='EXECUTION_UNKNOWN'",
        (call_id,),
    ).fetchone()[0]
    assert count == 1


def test_context_recheck_rejects_binding_or_server_change(auth_db, target):
    match, _ = target
    name = match["tool_name"]
    previous = current_tool(auth_db, name)
    assert require_unchanged(auth_db, name, previous)["definition_id"] == previous["definition_id"]
    auth_db.execute(
        "UPDATE tool_definitions SET resource_binding_json=? WHERE id=?",
        ('{"action":"write","resource_argument":"record_id"}', previous["definition_id"]),
    )
    with pytest.raises(AuthError, match="DEFINITION_CHANGED"):
        require_unchanged(auth_db, name, previous)
    current = current_tool(auth_db, name)
    auth_db.execute("UPDATE mcp_servers SET is_enabled=0 WHERE id=?", (current["server_id"],))
    with pytest.raises(AuthError, match="DEFINITION_CHANGED"):
        require_unchanged(auth_db, name, current)
