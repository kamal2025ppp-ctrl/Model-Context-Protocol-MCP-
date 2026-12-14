"""MCP ingress and fail-closed preflight tests."""

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.authentication.tokens import timestamp
from app.database.manager import Database
from app.discovery import store
from app.discovery.definitions import inspect_definition
from app.gateway import transport
from app.main import create_app
from app.schemas.discovery import Approve
from app.services import agents

ORIGIN = "http://127.0.0.1:8000"
PROTOCOL = "2025-11-25"
PASSWORD = "local-test-password-123"


@pytest.fixture
def identity(auth_db):
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Gateway agent", owner)
    issued = agents.issue(auth_db, owner, agent["id"])
    return agent["id"], issued["credential"]


def headers(credential, sid=None):
    result = {
        "Authorization": "Bearer " + credential,
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": PROTOCOL,
    }
    if sid:
        result["Mcp-Session-Id"] = sid
    return result


def rpc(client, h, method, params=None, request_id=1):
    body = {"jsonrpc": "2.0", "method": method}
    if request_id is not None:
        body["id"] = request_id
    if params is not None:
        body["params"] = params
    return client.post("/mcp", headers=h, json=body)


def initialize(client, credential):
    h = headers(credential)
    response = rpc(
        client,
        h,
        "initialize",
        {
            "protocolVersion": PROTOCOL,
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "1"},
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["result"]["protocolVersion"] == PROTOCOL
    assert response.json()["result"]["capabilities"]["tools"]["listChanged"] is False
    return headers(credential, response.headers["Mcp-Session-Id"])


def ready(client, credential):
    h = initialize(client, credential)
    response = rpc(client, h, "notifications/initialized", request_id=None)
    assert response.status_code == 202
    return h


def test_session_lifecycle(client, identity):
    _, credential = identity
    assert client.post("/mcp", json={}).status_code == 401
    h = initialize(client, credential)
    response = rpc(client, h, "tools/list")
    assert response.json()["error"]["code"] == -32600
    assert rpc(client, h, "notifications/initialized", request_id=None).status_code == 202
    assert rpc(client, h, "ping").json()["result"] == {}
    assert rpc(client, h, "tools/list").json()["result"] == {"tools": []}
    assert rpc(client, h, "resources/list").json()["error"]["code"] == -32601
    assert client.get("/mcp", headers=h).status_code == 405
    assert client.delete("/mcp", headers=h).status_code == 204
    assert rpc(client, h, "ping").status_code == 404


def test_credential_rotation_and_session_binding(client, auth_db, identity):
    agent_id, credential = identity
    h = ready(client, credential)
    owner = auth_db.execute("SELECT owner_id FROM agents WHERE id=?", (agent_id,)).fetchone()[0]
    other = agents.create_agent(auth_db, owner, "Other agent", owner)
    other_token = agents.issue(auth_db, owner, other["id"])["credential"]
    other_headers = headers(other_token, h["Mcp-Session-Id"])
    assert rpc(client, other_headers, "ping").status_code == 404
    new = agents.issue(auth_db, owner, agent_id)["credential"]
    assert rpc(client, h, "ping").status_code == 401
    rotated = headers(new, h["Mcp-Session-Id"])
    assert rpc(client, rotated, "ping").status_code == 404
    assert rpc(client, ready(client, new), "ping").status_code == 200


def test_expired_credential(client, identity, auth_db):
    agent_id, credential = identity
    h = ready(client, credential)
    auth_db.execute("UPDATE agents SET expires_at=? WHERE id=?", (timestamp(-1), agent_id))
    assert rpc(client, h, "ping").status_code == 401


def test_transport_rejects_invalid_requests(client, identity):
    _, credential = identity
    h = ready(client, credential)
    assert rpc(client, {**h, "Origin": "https://example.invalid"}, "ping").status_code == 403
    assert rpc(client, {**h, "MCP-Protocol-Version": "old"}, "ping").status_code == 400
    assert rpc(client, {**h, "Accept": "application/json"}, "ping").status_code == 406
    response = client.post("/mcp", headers=h, content=b"{}")
    assert response.status_code == 415
    assert rpc(client, headers(credential), "ping").status_code == 400
    h = {**h, "Content-Type": "application/json"}
    for body in (b'{"id":1,"id":2}', b'{"value":NaN}', b'{"value":1e999}', b"{"):
        response = client.post("/mcp", headers=h, content=body)
        assert response.json()["error"]["code"] == -32700
    response = client.post("/mcp", headers=h, content=b"[" + b"[" * 18 + b"]" * 19)
    assert response.json()["error"]["code"] == -32700
    assert client.post("/mcp", headers=h, content=b" " * 65537).status_code == 413
    assert client.post("/mcp", headers=h, json=[]).json()["error"]["code"] == -32600
    response = rpc(client, h, "tools/call", {"name": "test", "arguments": []})
    assert response.json()["error"]["code"] == -32602


def test_unknown_tool_denied_and_audited(client, auth_db, identity):
    agent_id, credential = identity
    h = ready(client, credential)
    secret = "sensitive-example-value"
    response = rpc(client, h, "tools/call", {"name": "unknown", "arguments": {"secret": secret}})
    assert response.status_code == 200
    result = response.json()["result"]
    assert result["isError"]
    assert result["content"][0]["text"] == "TOOL_NOT_AVAILABLE"
    call_id = result["_meta"]["sentinelCallId"]
    row = auth_db.execute("SELECT * FROM tool_calls WHERE id=?", (call_id,)).fetchone()
    assert row["agent_id"] == agent_id
    assert row["decision"] == "DENY"
    assert row["execution_status"] == "NOT_SENT"
    assert row["arguments_safe_json"] is None
    assert secret not in json.dumps(dict(row))
    audit = auth_db.execute("SELECT * FROM audit_logs WHERE call_id=?", (call_id,)).fetchone()
    assert audit["outcome"] == "DENY"
    assert secret not in json.dumps(dict(audit))


def test_approved_tool_preflight_with_real_stdio(auth_path, auth_db, identity, tmp_path):
    _, credential = identity
    script = Path(__file__).resolve().parents[1] / "fixtures" / "mcp_stdio_server.py"
    profile = tmp_path / "profiles.json"
    profile.write_text(
        json.dumps({"fixture": {"executable": sys.executable, "script": str(script)}}),
        encoding="utf-8",
    )
    with TestClient(create_app(auth_path, ORIGIN, profile), base_url=ORIGIN) as client:
        login = client.post(
            "/api/v1/auth/login",
            headers={"Origin": ORIGIN},
            json={"username": "admin", "password": PASSWORD},
        )
        assert login.status_code == 200
        admin = login.json()["user"]["id"]
        admin_headers = {"Origin": ORIGIN, "X-CSRF-Token": client.cookies["sentinel_csrf"]}
        response = client.post(
            "/api/v1/servers",
            headers=admin_headers,
            json={"name": "Fixture", "profile_key": "fixture"},
        )
        assert response.status_code == 201
        server_id = response.json()["id"]
        response = client.post(f"/api/v1/servers/{server_id}/connect", headers=admin_headers)
        assert response.status_code == 200
        response = client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "username": "security",
                "display_name": "Security",
                "password": PASSWORD,
                "role": "SECURITY_ADMIN",
            },
        )
        assert response.status_code == 201
        response = client.post(
            "/api/v1/auth/login",
            headers={"Origin": ORIGIN},
            json={"username": "security", "password": PASSWORD},
        )
        assert response.status_code == 200
        sec_headers = {"Origin": ORIGIN, "X-CSRF-Token": client.cookies["sentinel_csrf"]}
        response = client.post(f"/api/v1/servers/{server_id}/discover", headers=sec_headers)
        assert response.status_code == 200, response.text
        tool = client.get("/api/v1/tools").json()["items"][0]
        version = client.get(f"/api/v1/tools/{tool['id']}/definitions").json()["items"][0]
        body = {
            "expected_hash": version["definition_hash"],
            "note": "Fixture reviewed",
            "binding": {"action": "read", "resource_argument": "value"},
        }
        response = client.post(
            f"/api/v1/definitions/{version['id']}/approve", headers=sec_headers, json=body
        )
        assert response.status_code == 200, response.text
        h = ready(client, credential)
        assert rpc(client, h, "tools/list").json()["result"]["tools"] == []
        name = tool["public_name"]
        bad = rpc(client, h, "tools/call", {"name": name, "arguments": {"value": 12}})
        assert bad.json()["result"]["content"][0]["text"] == "INVALID_SCHEMA"
        valid = rpc(client, h, "tools/call", {"name": name, "arguments": {"value": "F001"}})
        assert valid.json()["result"]["content"][0]["text"] == "POLICY_UNAVAILABLE"
        stored = auth_db.execute("SELECT * FROM tool_calls ORDER BY rowid DESC").fetchone()
        assert stored["decision"] == "DENY"
        assert stored["execution_status"] == "NOT_SENT"
        assert stored["definition_id"] == version["id"]
        assert stored["resource_key"] != "F001"
        # Simulate a different approved snapshot, then verify the real server
        # catalog mismatch supersedes it before any future dispatch is possible.
        changed = inspect_definition(
            {**version["definition"], "description": "Changed synthetic metadata"}
        )
        store.synchronize(auth_db, admin, server_id, [changed])
        latest = store.definitions(auth_db, tool["id"], 0, 1)["items"][0]
        store.review(
            auth_db,
            admin,
            latest["id"],
            Approve(
                expected_hash=latest["definition_hash"],
                note="Synthetic test",
                binding={"action": "read", "resource_argument": "value"},
            ),
            True,
        )
        response = rpc(client, h, "tools/call", {"name": name, "arguments": {"value": "F001"}})
        assert response.json()["result"]["content"][0]["text"] == "DEFINITION_CHANGED"
        assert store.get_tool(auth_db, tool["id"])["status"] == "SUSPENDED"
        assert (
            auth_db.execute(
                "SELECT count(*) FROM tool_calls WHERE execution_status<>'NOT_SENT'"
            ).fetchone()[0]
            == 0
        )


def test_credential_revoked_during_body_read(client, identity, monkeypatch):
    agent_id, credential = identity

    async def revoked_body(request):
        with Database(client.app.state.auth.database.path).session(write=True) as db:
            db.execute("UPDATE agents SET expires_at=? WHERE id=?", (timestamp(-1), agent_id))
        return b'{"jsonrpc":"2.0","id":1,"method":"ping"}'

    h = ready(client, credential)
    monkeypatch.setattr(transport, "_read", revoked_body)
    assert rpc(client, h, "ping").status_code == 401


def test_body_timeout_releases_reservation(client, identity, monkeypatch):
    _, credential = identity
    h = ready(client, credential)

    async def timed_out(request):
        raise TimeoutError

    monkeypatch.setattr(transport, "_read", timed_out)
    response = rpc(client, h, "ping")
    assert response.status_code == 408
    assert response.json()["error"] == "REQUEST_TIMEOUT"
    assert client.app.state.admission_limit.active == 0
