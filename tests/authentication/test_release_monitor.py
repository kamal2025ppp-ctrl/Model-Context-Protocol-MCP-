"""Idle catalog monitor and readiness regressions."""

import asyncio
from types import SimpleNamespace

import pytest

from app.authentication.errors import AuthError
from app.database.manager import Database
from app.discovery import monitor, store
from app.discovery.definitions import inspect_definition
from app.policy_engine.opa import trusted_source
from app.schemas.discovery import Approve


@pytest.mark.asyncio
async def test_monitor_suspends_changed_definition(auth_path, auth_db, monkeypatch):
    actor = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    sid = auth_db.execute(
        """INSERT INTO mcp_servers(name,profile_key,protocol_version,is_enabled)
        VALUES ('Monitor fixture','fixture','2025-11-25',1)"""
    ).lastrowid
    document = {
        "name": "fixture",
        "inputSchema": {
            "type": "object",
            "properties": {"value": {"type": "string"}},
            "required": ["value"],
        },
    }
    store.synchronize(auth_db, actor, sid, [inspect_definition(document)])
    tool = store.list_tools(auth_db, 0, 1)["items"][0]
    version = store.definitions(auth_db, tool["id"], 0, 1)["items"][0]
    store.review(
        auth_db,
        actor,
        version["id"],
        Approve(
            expected_hash=version["definition_hash"],
            note="Synthetic monitor fixture",
            binding={"action": "read", "resource_argument": "value"},
        ),
        True,
    )
    future = asyncio.get_running_loop().create_future()
    future.set_result(object())
    pool = SimpleNamespace(
        connections={sid: SimpleNamespace(ready=future)},
        lock=asyncio.Lock(),
        state=lambda _: "CONNECTED",
    )

    async def changed(_):
        return [inspect_definition({**document, "description": "Changed fixture"})]

    monkeypatch.setattr(monitor, "read_catalog", changed)
    await monitor.poll_once(Database(auth_path), pool)
    assert store.get_tool(auth_db, tool["id"])["status"] == "SUSPENDED"
    assert store.get_definition(auth_db, version["id"])["review_status"] == "SUPERSEDED"


def test_readiness_probes_and_denies_unauthorized(client):
    class Engine:
        def evaluate(self, source, payload, query):
            assert source == trusted_source()
            assert payload == {"rules": []}
            assert query == "decision"
            return "DENY"

    client.app.state.opa = Engine()
    url = "/api/v1/health/readiness"
    assert client.get(url).status_code == 401
    response = client.post(
        "/api/v1/auth/login",
        headers={"Origin": "http://127.0.0.1:8000"},
        json={"username": "admin", "password": "local-test-password-123"},
    )
    assert response.status_code == 200
    result = client.get(url).json()
    assert result["opa_probe_passed"] is True
    assert result["prerequisites_met"] is False

    class FailedEngine:
        def evaluate(self, source, payload, query):
            raise AuthError(503, "POLICY_UNAVAILABLE")

    client.app.state.opa = FailedEngine()
    assert client.get(url).json()["opa_probe_passed"] is False
