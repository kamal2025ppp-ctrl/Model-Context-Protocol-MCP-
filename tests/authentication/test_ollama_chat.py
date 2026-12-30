"""Exercise the session-bound planning route without downloading a model."""

import json
from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient

from ai_agent.contracts import Call, Reply
from ai_agent.dlp import DLPError
from app.api.v1 import chat
from app.audit.observability import safe_details
from app.database.manager import Database
from app.main import create_app
from app.security import model_dlp
from app.services import agents, users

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

        async def ambiguous(request):
            entries = await visible(request)
            return [*entries, {**entries[0], "name": "other.read_record"}]

        monkeypatch.setattr(chat, "visible_tools", ambiguous)
        conflict = client.post(path + "/plan", headers=headers, json=body)
        assert conflict.status_code == 409
        assert conflict.json() == {"error": "CHAT_TOOL_UNAVAILABLE"}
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
            assert not tools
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
        # Space independent classification examples outside the incident window.
        clock = model_dlp.timestamp
        offset = 0
        monkeypatch.setattr(model_dlp, "timestamp", lambda seconds=0: clock(offset + seconds))
        for secret in secrets:
            offset += 61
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

        offset += 61
        for expected in (422, 422, 429):
            blocked = client.post(path + "/plan", headers=headers, json={"prompt": "ADMIN"})
            assert blocked.status_code == expected
        assert blocked.json() == {"error": "MODEL_COOLDOWN"}
        assert blocked.headers["retry-after"] == "120"
        offset += 90
        paused = client.post(path + "/plan", headers=headers, json={"prompt": "Read F001"})
        assert paused.status_code == 429
        assert 29 <= int(paused.headers["retry-after"]) <= 30
        assert len(requests) == 3
        assert len(discovery) == 2  # General questions carry no tool catalog.
        for table, column in (("audit_logs", "event_code"), ("security_events", "event_type")):
            rows = auth_db.execute(
                f"SELECT details_json FROM {table} WHERE {column}='MODEL_COOLDOWN'"
            ).fetchall()
            assert len(rows) == 1
            assert safe_details(rows[0][0]) == {"reason": "REPEATED_MODEL_INPUT_BLOCKS"}
        offset += 31
        resumed = client.post(path + "/plan", headers=headers, json={"prompt": "Read F001"})
        assert resumed.status_code == 200
        assert len(requests) == 4


def test_model_incident_is_atomic_and_owner_scoped(auth_path, auth_db):
    admin = auth_db.execute("SELECT id,password_hash FROM users WHERE username='admin'").fetchone()
    owner = admin["id"]
    other = users.create_user(auth_db, owner, "other", "Other", admin["password_hash"], "OPERATOR")
    first = agents.create_agent(auth_db, owner, "First", owner)
    second = agents.create_agent(auth_db, owner, "Second", owner)
    database = Database(auth_path)
    blocked = DLPError("UNTRUSTED_INSTRUCTION")
    with database.session(write=True) as db:
        for _ in range(3):
            assert not model_dlp.record_block(db, first, blocked)
            output = DLPError("MODEL_INTENT_MISMATCH", output=True)
            assert not model_dlp.record_block(db, first, output)
        assert not model_dlp.retry_after(db, owner)

    def submit(agent):
        with database.session(write=True) as db:
            return model_dlp.record_block(db, agent, blocked, user_input=True)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(submit, [first, second] * 3))
    assert results.count(0) == 2
    with Database(auth_path).session() as db:
        assert model_dlp.retry_after(db, owner) > 0
        assert model_dlp.retry_after(db, other["id"]) == 0
        rows = db.execute(
            "SELECT count(*) FROM audit_logs WHERE event_code='MODEL_COOLDOWN'"
        ).fetchone()
        assert rows[0] == 1
