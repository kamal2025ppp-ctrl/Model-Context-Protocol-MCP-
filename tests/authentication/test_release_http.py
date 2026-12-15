"""Actual loopback HTTP interoperability with the official MCP SDK."""

import asyncio
import json
import socket
import sys
from pathlib import Path
from statistics import median
from threading import Thread
from time import monotonic, perf_counter, sleep

import httpx
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from app.main import create_app
from app.services import agents

PASSWORD = "local-test-password-123"


def test_real_http_sdk_and_parallel_calls(auth_path, auth_db, tmp_path):
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Release fixture", owner)
    credential = agents.issue(auth_db, owner, agent["id"])["credential"]
    script = Path(__file__).resolve().parents[1] / "fixtures" / "mcp_stdio_server.py"
    profile = tmp_path / "release-profiles.json"
    profile.write_text(
        json.dumps({"fixture": {"executable": sys.executable, "script": str(script)}}),
        encoding="utf-8",
    )
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        app = create_app(auth_path, origin, profile)
        server = uvicorn.Server(uvicorn.Config(app, log_level="warning", access_log=False))
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            deadline = monotonic() + 15
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.05)
            assert server.started
            with httpx.Client(base_url=origin, timeout=20, trust_env=False) as client:

                def login(username):
                    res = client.post(
                        "/api/v1/auth/login",
                        headers={"Origin": origin},
                        json={"username": username, "password": PASSWORD},
                    )
                    assert res.status_code == 200, res.text
                    return {"Origin": origin, "X-CSRF-Token": client.cookies["sentinel_csrf"]}

                h = login("admin")
                res = client.post(
                    "/api/v1/users",
                    headers=h,
                    json={
                        "username": "security",
                        "display_name": "Security",
                        "password": PASSWORD,
                        "role": "SECURITY_ADMIN",
                    },
                )
                assert res.status_code == 201
                res = client.post(
                    "/api/v1/servers", headers=h, json={"name": "Fixture", "profile_key": "fixture"}
                )
                assert res.status_code == 201
                sid = res.json()["id"]
                res = client.post(f"/api/v1/servers/{sid}/connect", headers=h)
                assert res.status_code == 200
                h = login("security")
                res = client.post(f"/api/v1/servers/{sid}/discover", headers=h)
                assert res.status_code == 200
                tool = client.get("/api/v1/tools").json()["items"][0]
                versions = client.get(f"/api/v1/tools/{tool['id']}/definitions").json()
                definition = versions["items"][0]
                res = client.post(
                    f"/api/v1/definitions/{definition['id']}/approve",
                    headers=h,
                    json={
                        "expected_hash": definition["definition_hash"],
                        "note": "Synthetic release test",
                        "binding": {"action": "read", "resource_argument": "value"},
                    },
                )
                assert res.status_code == 200, res.text
                res = client.post(
                    "/api/v1/policies",
                    headers=h,
                    json={
                        "rules": [
                            {
                                "agent_id": agent["id"],
                                "tool_name": tool["public_name"],
                                "definition_hash": definition["definition_hash"],
                                "action": "read",
                                "resource": "F001",
                                "effect": "ALLOW",
                            }
                        ]
                    },
                )
                assert res.status_code == 201, res.text
                policy = res.json()
                res = client.post(
                    f"/api/v1/policies/{policy['id']}/activate",
                    headers=h,
                    json={"expected_hash": policy["policy_hash"]},
                )
                assert res.status_code == 200, res.text

            async def exercise():
                async with httpx.AsyncClient(
                    headers={"Authorization": "Bearer " + credential},
                    timeout=20,
                    trust_env=False,
                ) as http:
                    async with streamable_http_client(
                        origin + "/mcp", http_client=http
                    ) as (reader, writer, _):
                        async with ClientSession(reader, writer) as session:
                            initialized = await session.initialize()
                            assert initialized.protocolVersion == "2025-11-25"
                            listed = await session.list_tools()
                            assert [item.name for item in listed.tools] == [tool["public_name"]]

                            async def allowed():
                                start = perf_counter()
                                result = await session.call_tool(
                                    tool["public_name"], {"value": "F001"}
                                )
                                assert not result.isError
                                assert result.structuredContent == {"result": "F001"}
                                return (perf_counter() - start) * 1000

                            await allowed()
                            samples = []
                            for _ in range(4):
                                batch = await asyncio.gather(*(allowed() for _ in range(5)))
                                samples.extend(batch)
                            denied = await session.call_tool(
                                tool["public_name"], {"value": "F002"}
                            )
                            assert denied.isError
                            report = {
                                "samples": len(samples),
                                "concurrency": 5,
                                "median_ms": round(median(samples), 3),
                                "max_ms": round(max(samples), 3),
                            }
                            print("SENTINEL_HTTP " + json.dumps(report))

            asyncio.run(asyncio.wait_for(exercise(), timeout=90))
        finally:
            server.should_exit = True
            thread.join(timeout=20)
            assert not thread.is_alive()
