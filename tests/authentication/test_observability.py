"""Administrative observability integration and redaction regressions."""

import json
from uuid import uuid4

import pytest

from app.authentication.tokens import timestamp
from app.discovery.definitions import fingerprint
from app.services import agents

PREFIX = "/api/v1"
ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "local-test-password-123"


def login(client, username="admin"):
    result = client.post(
        PREFIX + "/auth/login",
        headers={"Origin": ORIGIN},
        json={"username": username, "password": PASSWORD},
    )
    assert result.status_code == 200
    return {"Origin": ORIGIN, "X-CSRF-Token": client.cookies["sentinel_csrf"]}


def add_user(client, headers, username, role):
    result = client.post(
        PREFIX + "/users",
        headers=headers,
        json={
            "username": username,
            "display_name": username,
            "password": PASSWORD,
            "role": role,
        },
    )
    assert result.status_code == 201


@pytest.fixture
def recorded(auth_db):
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Audit agent", owner)
    call_id = str(uuid4())
    auth_db.execute(
        """INSERT INTO tool_calls
        (id,agent_id,rpc_id,tool_name,arguments_hash,arguments_safe_json,resource_key,
        decision,reason_code,execution_status,response_status,created_at)
        VALUES (?,?,'1','unregistered_secret_name',?,'{"secret":"hidden"}',?,
        'DENY','INVALID_SCHEMA','NOT_SENT','ERROR',?)""",
        (call_id, agent["id"], fingerprint({"secret": "hidden"}), "resource-secret", timestamp()),
    )
    event_id = auth_db.execute(
        """INSERT INTO security_events
        (call_id,event_type,severity,details_json,review_status,created_at)
        VALUES (?,'INVALID_ARGUMENTS','MEDIUM',?,'OPEN',?)""",
        (call_id, json.dumps({"reason": "INVALID_SCHEMA", "secret": "hidden"}), timestamp()),
    ).lastrowid
    log_id = auth_db.execute(
        """INSERT INTO audit_logs
        (agent_id,call_id,event_code,object_ref,outcome,details_json,created_at)
        VALUES (?,?,'TOOL_CALL',?,'DENY',?,?)""",
        (
            agent["id"],
            call_id,
            "call:" + call_id,
            json.dumps({"reason": "INVALID_SCHEMA", "password": "hidden"}),
            timestamp(),
        ),
    ).lastrowid
    return call_id, event_id, log_id


def test_read_filters_trace_and_redaction(client, recorded):
    call_id, event_id, log_id = recorded
    assert client.get(PREFIX + "/calls").status_code == 401
    login(client)
    response = client.get(PREFIX + "/calls?decision=DENY&limit=1")
    assert response.status_code == 200
    item = response.json()["items"][0]
    assert item["id"] == call_id
    assert item["tool_name"] is None
    assert "arguments_hash" not in item
    assert "resource_key" not in item
    assert "rpc_id" not in item
    assert client.get(PREFIX + "/calls?decision=ALLOW").json()["total"] == 0
    assert client.get(PREFIX + "/calls?limit=101").status_code == 422
    assert client.get(PREFIX + "/calls?start=2026-01-01").status_code == 422
    response = client.get(
        PREFIX + "/calls",
        params={"start": timestamp(60), "end": timestamp(120)},
    )
    assert response.json()["total"] == 0
    response = client.get(PREFIX + f"/audit/trace/{call_id}")
    assert response.status_code == 200
    assert response.json()["audit"]["total"] == 1
    assert response.json()["events"]["total"] == 1
    assert "hidden" not in response.text
    assert "resource-secret" not in response.text
    response = client.get(PREFIX + f"/events/{event_id}")
    assert response.json()["details"] == {"reason": "INVALID_SCHEMA"}
    response = client.get(PREFIX + f"/audit/{log_id}")
    assert response.json()["details"] == {"reason": "INVALID_SCHEMA"}
    assert client.get(PREFIX + "/decisions/statistics").json()["DENY"] == 1


def test_event_review_roles_and_audit(client, recorded):
    call_id, event_id, _ = recorded
    h = login(client)
    add_user(client, h, "security", "SECURITY_ADMIN")
    add_user(client, h, "auditor", "AUDITOR")
    add_user(client, h, "approver", "APPROVER")
    url = PREFIX + f"/events/{event_id}"
    body = {"reason": "CONFIRMED"}
    assert client.post(url + "/acknowledge", headers=h, json=body).status_code == 403
    h = login(client, "approver")
    assert client.get(url).status_code == 403
    h = login(client, "auditor")
    assert client.get(url).status_code == 200
    assert client.post(url + "/acknowledge", headers=h, json=body).status_code == 403
    response = client.get(PREFIX + "/audit/export", params={"call_id": call_id})
    assert response.status_code == 200
    assert "attachment" in response.headers["Content-Disposition"]
    assert "hidden" not in response.text
    h = login(client, "security")
    assert client.get(PREFIX + "/audit/export").status_code == 403
    assert client.post(url + "/resolve", headers=h, json=body).status_code == 409
    response = client.post(url + "/acknowledge", headers={"Origin": ORIGIN}, json=body)
    assert response.status_code == 403
    response = client.post(url + "/acknowledge", headers=h, json=body)
    assert response.json()["review_status"] == "ACKNOWLEDGED"
    assert client.post(url + "/acknowledge", headers=h, json=body).status_code == 409
    response = client.post(url + "/resolve", headers=h, json={"reason": "MITIGATED"})
    assert response.json()["review_status"] == "CLOSED"
    assert client.get(PREFIX + "/events?review_status=CLOSED").json()["total"] == 1
    stats = client.get(PREFIX + "/events/stats").json()
    assert stats["review_status"]["CLOSED"] == 1
    assert stats["severity"]["MEDIUM"] == 1
    response = client.get(PREFIX + "/audit", params={"call_id": call_id})
    assert response.json()["total"] == 3
    assert response.json()["items"][0]["details"]["review_reason"] == "MITIGATED"
    assert client.delete(url, headers=h).status_code == 405


def test_login_denial_event(client):
    response = client.post(
        PREFIX + "/auth/login",
        headers={"Origin": ORIGIN},
        json={"username": "admin", "password": "wrong-password"},
    )
    assert response.status_code == 401
    login(client)
    response = client.get(PREFIX + "/events?event_type=AUTHENTICATION_DENIED")
    assert response.json()["total"] == 1
    assert "wrong-password" not in response.text


def test_gateway_denial_creates_event(client, auth_db):
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Denied agent", owner)
    token = agents.issue(auth_db, owner, agent["id"])["credential"]
    h = {
        "Authorization": "Bearer " + token,
        "Accept": "application/json, text/event-stream",
        "MCP-Protocol-Version": "2025-11-25",
    }
    response = client.post(
        "/mcp",
        headers=h,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "fixture", "version": "1"},
            },
        },
    )
    assert response.status_code == 200
    h["Mcp-Session-Id"] = response.headers["Mcp-Session-Id"]
    response = client.post(
        "/mcp", headers=h, json={"jsonrpc": "2.0", "method": "notifications/initialized"}
    )
    assert response.status_code == 202
    response = client.post(
        "/mcp",
        headers=h,
        json={
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "unknown_tool", "arguments": {"secret": "hidden"}},
        },
    )
    assert response.status_code == 200
    call_id = response.json()["result"]["_meta"]["sentinelCallId"]
    login(client)
    response = client.get(PREFIX + "/events", params={"call_id": call_id})
    item = response.json()["items"][0]
    assert item["event_type"] == "UNAUTHORIZED_TOOL_CALL"
    assert item["severity"] == "MEDIUM"
    assert item["details"] == {"reason": "TOOL_NOT_AVAILABLE"}
    assert "hidden" not in response.text
