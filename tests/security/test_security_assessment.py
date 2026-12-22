"""Cross-boundary security regressions using isolated databases and synthetic data."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from ai_agent.contracts import Reply
from app.api.v1 import chat
from app.approvals import store
from app.audit.integrity import verify
from app.authentication.bootstrap import bootstrap_admin
from app.authentication.tokens import timestamp
from app.database.initializer import initialize
from app.database.manager import Database
from app.main import create_app
from app.services import agents, users

ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "synthetic-assessment-password-123"
PREFIX = "/api/v1"
PROTOCOL = "2025-11-25"
RPC = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "initialize",
    "params": {
        "protocolVersion": PROTOCOL,
        "capabilities": {},
        "clientInfo": {"name": "assessment", "version": "1"},
    },
}
HEADERS = {
    "Origin": ORIGIN,
    "Accept": "application/json, text/event-stream",
    "MCP-Protocol-Version": PROTOCOL,
}
PING = {"jsonrpc": "2.0", "id": 2, "method": "ping"}

# Independent expectations, deliberately not derived from ROLE_PERMISSIONS.
ACCESS = {
    "/users": {"SYSTEM_ADMIN"},
    "/roles": {"SYSTEM_ADMIN"},
    "/agents": {"SYSTEM_ADMIN"},
    "/chat/agents": {"SYSTEM_ADMIN"},
    "/servers": {"SYSTEM_ADMIN", "SECURITY_ADMIN", "OPERATOR"},
    "/tools": {"SYSTEM_ADMIN", "SECURITY_ADMIN"},
    "/policies": {"SECURITY_ADMIN"},
    "/approvals": {"SECURITY_ADMIN", "APPROVER"},
    "/approvals/my-decisions": {"APPROVER"},
    "/audit": {"SYSTEM_ADMIN", "SECURITY_ADMIN", "AUDITOR"},
    "/events": {"SYSTEM_ADMIN", "SECURITY_ADMIN", "AUDITOR"},
    "/calls": {"SYSTEM_ADMIN", "SECURITY_ADMIN", "AUDITOR"},
    "/settings": {"SYSTEM_ADMIN"},
    "/backups": {"SYSTEM_ADMIN"},
    "/dashboard/overview": {"SYSTEM_ADMIN", "SECURITY_ADMIN"},
    "/maintenance/retention": {"SYSTEM_ADMIN"},
}


class SecurityAssessment(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "assessment.sqlite3"
        self.database = Database(path)
        initialize(path)
        bootstrap_admin(self.database, "admin", "Synthetic administrator", PASSWORD)
        with self.database.session(write=True) as db:
            admin = db.execute(
                "SELECT id,password_hash FROM users WHERE username='admin'"
            ).fetchone()
            self.owner = admin["id"]
            self.agent = agents.create_agent(db, self.owner, "Assessment agent", self.owner)["id"]
            self.second_agent = agents.create_agent(db, self.owner, "Second", self.owner)["id"]
            self.other = users.create_user(
                db, self.owner, "other-owner", "Other", admin["password_hash"], "SYSTEM_ADMIN"
            )["id"]
            self.other_agent = agents.create_agent(db, self.owner, "Other agent", self.other)["id"]
            self.credential = agents.issue(db, self.owner, self.agent)["credential"]
            for role in ("SECURITY_ADMIN", "OPERATOR", "APPROVER", "AUDITOR"):
                users.create_user(db, self.owner, role.lower(), role, admin["password_hash"], role)
        with patch.dict(os.environ, {"MCP_SENTINEL_OLLAMA": "1"}):
            self.app = create_app(path, ORIGIN, demo_mode=True)
        self.client = TestClient(self.app, base_url=ORIGIN)
        self.client.__enter__()
        self.addCleanup(self.client.__exit__, None, None, None)

    def login(self, username="admin"):
        context = uuid4().hex
        headers = {**HEADERS, "X-Sentinel-Context": context}
        response = self.client.post(
            PREFIX + "/auth/login",
            headers=headers,
            json={"username": username, "password": PASSWORD},
        )
        self.assertEqual(response.status_code, 200, response.text)
        headers["X-CSRF-Token"] = self.client.cookies[f"sentinel_csrf_{context}"]
        return headers

    def initialize_mcp(self, path, headers):
        response = self.client.post(path, headers=headers, json=RPC)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("result", response.json())
        h = {**headers, "Mcp-Session-Id": response.headers["Mcp-Session-Id"]}
        response = self.client.post(
            path, headers=h, json={"jsonrpc": "2.0", "method": "notifications/initialized"}
        )
        self.assertEqual(response.status_code, 202, response.text)
        return h

    def assert_error(self, response, status, code):
        self.assertEqual(response.status_code, status, response.text)
        self.assertEqual(response.json(), {"error": code})

    def chat_path(self, agent=None):
        return f"{PREFIX}/chat/{agent or self.agent}"

    def test_role_endpoint_matrix_and_rogue_database_grant(self):
        # Simulate a stray database permission: the fixed role ceiling must still hold.
        with self.database.session(write=True) as db:
            db.execute(
                """INSERT INTO role_permissions(role_id,permission_id)
                SELECT r.id,p.id FROM roles r,permissions p
                WHERE r.code='APPROVER' AND p.code='agents.manage'"""
            )
        for path in ACCESS:
            with self.subTest(role="anonymous", path=path):
                self.assertEqual(self.client.get(PREFIX + path).status_code, 401)
        for role in ("SYSTEM_ADMIN", "SECURITY_ADMIN", "OPERATOR", "APPROVER", "AUDITOR"):
            h = self.login("admin" if role == "SYSTEM_ADMIN" else role.lower())
            for path, allowed in ACCESS.items():
                with self.subTest(role=role, path=path):
                    response = self.client.get(PREFIX + path, headers=h)
                    self.assertEqual(response.status_code, 200 if role in allowed else 403)
            if role == "APPROVER":
                me = self.client.get(PREFIX + "/auth/me", headers=h).json()
                self.assertNotIn("agents.manage", me["permissions"])
            with self.subTest(role=role, path="/audit/integrity"):
                response = self.client.post(PREFIX + "/audit/integrity", headers=h)
                self.assertEqual(response.status_code, 200 if role in ACCESS["/audit"] else 403)

    def test_browser_sessions_and_agents_are_independently_scoped(self):
        path = self.chat_path()
        first = self.initialize_mcp(path + "/mcp", self.login())
        second = self.initialize_mcp(path + "/mcp", self.login())
        other_path = self.chat_path(self.other_agent)
        other = self.initialize_mcp(other_path + "/mcp", self.login("other-owner"))
        self.assert_error(
            self.client.post(path + "/mcp", headers=other, json=PING), 403, "CHAT_AGENT_UNAVAILABLE"
        )
        for url, h in (
            (self.chat_path(self.second_agent) + "/mcp", first),
            (path + "/mcp", {**second, "Mcp-Session-Id": first["Mcp-Session-Id"]}),
        ):
            self.assert_error(self.client.post(url, headers=h, json=PING), 404, "SESSION_INVALID")
        self.assert_error(
            self.client.post(
                path + "/mcp", headers={**first, "X-CSRF-Token": second["X-CSRF-Token"]}, json=PING
            ),
            403,
            "CSRF_INVALID",
        )
        self.assert_error(
            self.client.post("/mcp", headers=first, json=PING), 401, "AGENT_CREDENTIAL_INVALID"
        )
        self.assertEqual(self.client.post(PREFIX + "/auth/logout", headers=first).status_code, 200)
        self.assert_error(
            self.client.post(path + "/mcp", headers=first, json=PING), 401, "SESSION_INVALID"
        )
        for url, h in ((path, second), (self.chat_path(self.other_agent), other)):
            self.assertIn("result", self.client.post(url + "/mcp", headers=h, json=PING).json())

    def test_bearer_rotation_rejects_old_credentials_and_session(self):
        h = self.initialize_mcp("/mcp", {**HEADERS, "Authorization": "Bearer " + self.credential})
        with self.database.session(write=True) as db:
            fresh = agents.issue(db, self.owner, self.agent)["credential"]
        self.assert_error(
            self.client.post("/mcp", headers=h, json=PING), 401, "AGENT_CREDENTIAL_INVALID"
        )
        new = {**HEADERS, "Authorization": "Bearer " + fresh}
        self.assert_error(
            self.client.post(
                "/mcp", headers={**new, "Mcp-Session-Id": h["Mcp-Session-Id"]}, json=PING
            ),
            404,
            "SESSION_INVALID",
        )
        live = self.initialize_mcp("/mcp", new)
        self.assertIn("result", self.client.post("/mcp", headers=live, json=PING).json())

    def test_ambiguous_security_headers_are_rejected(self):
        bearer_headers = {**HEADERS, "Authorization": "Bearer " + self.credential}
        bearer = self.initialize_mcp("/mcp", bearer_headers)
        chat_path = self.chat_path()
        browser = self.initialize_mcp(chat_path + "/mcp", self.login())
        # Never contact an external or local model even if a regression lets this through.
        model_patch = patch.object(chat.OllamaPlanner, "propose", return_value=Reply("Hello"))
        model = model_patch.start()
        self.addCleanup(model_patch.stop)
        for path, h, name, value, status, code in (
            ("/mcp", bearer, "Origin", "https://untrusted.example", 403, "ORIGIN_INVALID"),
            ("/mcp", bearer, "Authorization", "Bearer invalid", 401, "AGENT_CREDENTIAL_INVALID"),
            ("/mcp", bearer, "Mcp-Session-Id", "invalid", 400, "SESSION_INVALID"),
            ("/mcp", bearer, "MCP-Protocol-Version", "invalid", 400, "PROTOCOL_VERSION_INVALID"),
            (chat_path + "/mcp", browser, "X-CSRF-Token", "invalid", 403, "CSRF_INVALID"),
            (chat_path + "/plan", browser, "Mcp-Session-Id", "invalid", 400, "SESSION_INVALID"),
        ):
            body = {"prompt": "Hello"} if path.endswith("/plan") else PING
            with self.subTest(path=path, header=name):
                self.assert_error(
                    self.client.post(path, headers=[*h.items(), (name, value)], json=body),
                    status,
                    code,
                )
        repeated = [*bearer_headers.items(), ("Authorization", "Bearer invalid")]
        self.assert_error(
            self.client.post("/mcp", headers=repeated, json=RPC), 401, "AGENT_CREDENTIAL_INVALID"
        )
        repeated = [*bearer.items(), ("Mcp-Session-Id", "invalid")]
        self.assert_error(self.client.delete("/mcp", headers=repeated), 400, "SESSION_INVALID")
        self.assertIn("result", self.client.post("/mcp", headers=bearer, json=PING).json())
        model.assert_not_called()

    def test_revocation_during_inference_suppresses_model_response(self):
        h = self.initialize_mcp(self.chat_path() + "/mcp", self.login())
        context = h["X-Sentinel-Context"]
        session = self.client.cookies[f"sentinel_session_{context}"]
        csrf = self.client.cookies[f"sentinel_csrf_{context}"]
        marker = "synthetic response must not be released"
        calls = []

        async def model(_self, prompt, tools, *, protected):
            calls.append(prompt)
            self.app.state.auth.logout(session, csrf, csrf)
            return Reply(marker)

        with patch.object(chat.OllamaPlanner, "propose", model):
            response = self.client.post(
                self.chat_path() + "/plan", headers=h, json={"prompt": "Hello"}
            )
        self.assert_error(response, 401, "SESSION_INVALID")
        self.assertEqual(calls, ["Hello"])
        self.assertNotIn(marker, response.text)
        with self.database.session() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM tool_calls").fetchone()[0], 0)
            self.assertEqual(verify(db)["status"], "VALID")

    def test_approval_session_and_cooldown_owner_boundaries(self):
        path = self.chat_path()
        h = self.initialize_mcp(path + "/mcp", self.login())
        context = h["X-Sentinel-Context"]
        session = self.client.cookies[f"sentinel_session_{context}"]
        other = self.initialize_mcp(path + "/mcp", self.login())
        other_path = self.chat_path(self.other_agent)
        other_owner = self.initialize_mcp(other_path + "/mcp", self.login("other-owner"))
        with self.database.session(write=True) as db:
            actor = self.app.state.auth.require_session(db, session)
            call_id = str(uuid4())
            db.execute(
                """INSERT INTO tool_calls
                (id,agent_id,rpc_id,tool_name,arguments_hash,decision,reason_code,
                execution_status,response_status,created_at)
                VALUES (?,?,'1','fixture.update_record',?,'REQUIRE_APPROVAL','APPROVAL_REQUIRED',
                'NOT_SENT','ERROR',?)""",
                (call_id, self.agent, "0" * 64, timestamp()),
            )
            approval = store.create(db, call_id, self.agent, dashboard_session=actor["session_id"])
        body = {"ids": [approval["id"]]}
        secret = "password: synthetic-privacy-marker"
        with patch.object(
            chat.OllamaPlanner, "propose", side_effect=AssertionError("model called")
        ):
            for expected in (422, 422, 429):
                response = self.client.post(path + "/plan", headers=h, json={"prompt": secret})
                self.assertEqual(response.status_code, expected)
                self.assertNotIn(secret, response.text)
            response = self.client.post(path + "/plan", headers=other, json={"prompt": "Hello"})
            self.assert_error(response, 429, "MODEL_COOLDOWN")
        with patch.object(chat.OllamaPlanner, "propose", return_value=Reply("Hello")):
            response = self.client.post(
                other_path + "/plan", headers=other_owner, json={"prompt": "Hello"}
            )
            self.assertEqual(response.json(), {"text": "Hello", "plan": None})
        response = self.client.post(path + "/approval-status", headers=h, json=body)
        self.assertEqual(response.json(), {"statuses": {approval["id"]: "PENDING"}})
        for url, headers in ((path, other), (other_path, other_owner)):
            response = self.client.post(url + "/approval-status", headers=headers, json=body)
            self.assertEqual(response.json(), {"statuses": {}})
        self.assert_error(
            self.client.post(
                PREFIX + f"/approvals/{approval['id']}/approve",
                headers=h,
                json={"note": "Synthetic review"},
            ),
            403,
            "PERMISSION_DENIED",
        )
        with self.database.session() as db:
            for table in ("audit_logs", "security_events"):
                data = json.dumps([dict(row) for row in db.execute(f"SELECT * FROM {table}")])
                self.assertNotIn(secret, data)
                self.assertNotIn("synthetic-privacy-marker", data)
            self.assertEqual(verify(db)["status"], "VALID")
            self.assertEqual(db.execute("SELECT count(*) FROM tool_calls").fetchone()[0], 1)
