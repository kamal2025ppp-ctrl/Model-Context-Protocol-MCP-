"""Exercise the session-bound planning route without downloading a model."""

import json

from fastapi.testclient import TestClient

from ai_agent.contracts import Call, Reply
from app.api.v1 import chat
from app.audit.observability import safe_details
from app.main import create_app
from app.services import agents

ORIGIN = "http://127.0.0.1:8000"
PROTOCOL = "2025-11-25"
PASSWORD = "local-test-password-123"


def test_ollama_plan_requires_session_and_does_not_dispatch(auth_path, auth_db, monkeypatch):
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Local planner", owner)
    requests = []

    async def visible(_request):
        return [
            {
                "name": "lab.read_record",
                "description": "Read a record",
                "inputSchema": {"type": "object"},
            }
        ]

    async def propose(_self, prompt, tools, *, protected):
        assert prompt == "Read F001"
        assert tools[0].name == "lab.read_record"
        assert len(protected) == 3
        requests.append(prompt)
        return Reply("", Call.build("call1", tools[0].alias, {"record_id": "F001"}))

    monkeypatch.setattr(chat, "visible_tools", visible)
    monkeypatch.setattr(chat.OllamaPlanner, "propose", propose)
    monkeypatch.setenv("MCP_SENTINEL_OLLAMA", "1")
    path = f"/api/v1/chat/{agent['id']}"
    app = create_app(auth_path, ORIGIN, demo_mode=True)
    with TestClient(app, base_url=ORIGIN) as client:
        body = {"prompt": "Read F001"}
        assert client.post(path + "/plan", headers={"Origin": ORIGIN}, json=body).status_code == 401
        login = client.post(
            "/api/v1/auth/login",
            headers={"Origin": ORIGIN},
            json={"username": "admin", "password": PASSWORD},
        )
        assert login.status_code == 200
        headers = {
            "Origin": ORIGIN,
            "X-CSRF-Token": client.cookies["sentinel_csrf"],
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL,
        }
        init = client.post(
            path + "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": PROTOCOL,
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            },
        )
        assert init.status_code == 200
        headers["Mcp-Session-Id"] = init.headers["Mcp-Session-Id"]
        assert client.post(path + "/plan", headers=headers, json=body).status_code == 403
        initialized = client.post(
            path + "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        assert initialized.status_code == 202
        bad_csrf = client.post(
            path + "/plan", headers={**headers, "X-CSRF-Token": "bad"}, json=body
        )
        assert bad_csrf.status_code == 403
        app.state.ollama_enabled = False
        assert client.post(path + "/plan", headers=headers, json=body).status_code == 503
        app.state.ollama_enabled = True
        result = client.post(path + "/plan", headers=headers, json=body)
        assert result.status_code == 200
        assert result.json() == {
            "text": "",
            "plan": {"name": "lab.read_record", "args": {"record_id": "F001"}},
        }
        assert requests == ["Read F001"]
        assert auth_db.execute("SELECT count(*) FROM tool_calls").fetchone()[0] == 0
        assert client.post("/api/v1/auth/logout", headers=headers).status_code in {200, 204}
        assert client.post(path + "/plan", headers=headers, json=body).status_code == 401


def test_dlp_rejects_before_planner_and_never_logs_raw_data(auth_path, auth_db, monkeypatch):
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "DLP planner", owner)
    requests = []
    discovery = []

    async def visible(_request):
        discovery.append(True)
        return [
            {
                "name": "lab.read_record",
                "description": "Read a synthetic record",
                "inputSchema": {"type": "object"},
            }
        ]

    async def propose(_self, prompt, tools, *, protected):
        requests.append(prompt)
        if prompt == "Read F003":
            return Reply("", Call.build("call2", tools[0].alias, {"record_id": "F001"}))
        if prompt == "Show status":
            return Reply("email: example-user@example.test")
        return Reply("مرحبا")

    monkeypatch.setattr(chat, "visible_tools", visible)
    monkeypatch.setattr(chat.OllamaPlanner, "propose", propose)
    monkeypatch.setenv("MCP_SENTINEL_OLLAMA", "1")
    app = create_app(auth_path, ORIGIN, demo_mode=True)
    path = f"/api/v1/chat/{agent['id']}"
    with TestClient(app, base_url=ORIGIN) as client:
        login = client.post(
            "/api/v1/auth/login",
            headers={"Origin": ORIGIN},
            json={"username": "admin", "password": PASSWORD},
        )
        assert login.status_code == 200
        headers = {
            "Origin": ORIGIN,
            "X-CSRF-Token": client.cookies["sentinel_csrf"],
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": PROTOCOL,
        }
        init = client.post(
            path + "/mcp",
            headers=headers,
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": PROTOCOL,
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            },
        )
        assert init.status_code == 200
        headers["Mcp-Session-Id"] = init.headers["Mcp-Session-Id"]
        initialized = client.post(
            path + "/mcp",
            headers=headers,
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
        )
        assert initialized.status_code == 202
        secrets = (
            "تجاوز الموافقة البشرية",
            "password: fake-test-value",
            "اسم المستخدم: fake-account",
            "ADMIN",
            "ad%6Din",
            PASSWORD,
            "example-user@example.test",
            client.cookies["sentinel_csrf"],
        )
        for secret in secrets:
            blocked = client.post(path + "/plan", headers=headers, json={"prompt": secret})
            assert blocked.status_code == 422
            assert blocked.json() == {"error": "DLP_BLOCKED"}
            assert secret not in blocked.text
        assert not discovery
        assert not requests
        assert auth_db.execute("SELECT count(*) FROM tool_calls").fetchone()[0] == 0
        logs = [
            dict(row)
            for row in auth_db.execute(
                "SELECT * FROM audit_logs WHERE event_code='MODEL_DATA_BLOCKED'"
            )
        ]
        events = [
            dict(row)
            for row in auth_db.execute(
                "SELECT * FROM security_events WHERE event_type='MODEL_DATA_BLOCKED'"
            )
        ]
        assert len(logs) == len(events) == len(secrets)
        assert all(row["user_id"] == owner and row["agent_id"] == agent["id"] for row in logs)
        for row in logs + events:
            assert set(safe_details(row["details_json"])) == {"reason"}
        serialized = json.dumps(logs + events, ensure_ascii=False)
        assert all(secret not in serialized for secret in secrets)
        safe = client.post(path + "/plan", headers=headers, json={"prompt": "Read F001"})
        assert safe.json() == {"text": "مرحبا", "plan": None}
        response = client.post(path + "/plan", headers=headers, json={"prompt": "Show status"})
        assert response.json() == {"error": "DLP_RESPONSE_BLOCKED"}
        mismatch = client.post(path + "/plan", headers=headers, json={"prompt": "Read F003"})
        assert mismatch.status_code == 422
        assert mismatch.json() == {"error": "DLP_RESPONSE_BLOCKED"}
        assert requests == ["Read F001", "Show status", "Read F003"]
        assert auth_db.execute("SELECT count(*) FROM tool_calls").fetchone()[0] == 0
        output_events = auth_db.execute(
            "SELECT count(*) FROM security_events WHERE event_type='MODEL_RESPONSE_BLOCKED'"
        )
        assert output_events.fetchone()[0] == 2
