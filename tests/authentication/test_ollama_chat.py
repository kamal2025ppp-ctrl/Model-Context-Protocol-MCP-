"""Exercise the session-bound planning route without downloading a model."""

from fastapi.testclient import TestClient

from ai_agent.contracts import Call, Reply
from app.api.v1 import chat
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
