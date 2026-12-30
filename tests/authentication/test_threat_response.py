"""End-to-end containment and separation of duties on synthetic identities."""

import pytest
from test_gateway import ready, rpc
from test_policy_engine import add_security, login

from app.authentication.tokens import timestamp
from app.services import agents

URL = "/api/v1/threat-response"


def identity(db, name):
    owner = db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(db, owner, name, owner)["id"]
    return agent, agents.issue(db, owner, agent)["credential"]


def denied(client, headers):
    payload = {"name": "unknown", "arguments": {}}
    result = rpc(client, headers, "tools/call", payload).json()["result"]
    assert result["_meta"]["sentinelDecision"] == "DENY"
    return result["_meta"]


def test_incident_lifecycle(client, auth_db, monkeypatch):
    monkeypatch.setenv("MCP_SENTINEL_AUTO_CONTAIN", "1")
    assert client.get(URL).status_code == 401
    admin = login(client)
    add_security(client, admin)
    rules = client.get(URL).json()["rules"]
    rules["threshold"] = 2
    assert client.put(URL, headers=admin, json=rules).status_code == 403
    security = login(client, "security")
    assert client.put(URL, headers={"Origin": security["Origin"]}, json=rules).status_code == 403
    invalid = {**rules, "threshold": True}
    assert client.put(URL, headers=security, json=invalid).status_code == 422
    assert client.put(URL, headers=security, json=rules).json()["version"] == 2
    assert client.put(URL, headers=security, json=rules).status_code == 409
    agent, token = identity(auth_db, "Restricted")
    other, valid = identity(auth_db, "Independent")
    h = ready(client, token)
    h2 = ready(client, valid)
    assert "sentinelContained" not in denied(client, h)
    assert "sentinelContained" not in denied(client, h2)
    decision = denied(client, h)
    assert decision["sentinelContained"] is True
    assert agents.get_agent(auth_db, other)["credential_valid"]
    assert not agents.get_agent(auth_db, agent)["is_active"]
    assert h["Mcp-Session-Id"] not in client.app.state.mcp_sessions.sessions
    assert rpc(client, h, "tools/list").status_code == 401
    item = client.get(URL).json()["items"][0]
    assert item["call_id"] == decision["sentinelCallId"]
    release = f"{URL}/{item['call_id']}/release"
    assert client.post(release, headers=security).status_code == 403
    admin = login(client)
    assert client.post(release, headers=admin).status_code == 409
    base = f"/api/v1/agents/{agent}"
    assert client.post(base + "/credentials", headers=admin).status_code == 409
    enable = client.patch(base + "/status", headers=admin, json={"is_active": True})
    assert enable.status_code == 409
    security = login(client, "security")
    event = f"/api/v1/events/{item['event_id']}"
    for action in ("acknowledge", "resolve"):
        r = client.post(f"{event}/{action}", headers=security, json={"reason": "MITIGATED"})
        assert r.status_code == 200, r.text
    admin = login(client)
    assert client.post(release, headers=admin).status_code == 200
    assert client.post(release, headers=admin).status_code == 409
    assert agents.get_agent(auth_db, agent)["is_active"]
    assert not agents.get_agent(auth_db, agent)["credential_valid"]
    assert rpc(client, h, "tools/list").status_code == 401
    fresh = client.post(base + "/credentials", headers=admin).json()["credential"]
    assert "sentinelContained" not in denied(client, ready(client, fresh))


@pytest.mark.parametrize("disabled", [True, False])
def test_hold_expiry_preserves_disable_and_revocation(client, auth_db, monkeypatch, disabled):
    monkeypatch.setenv("MCP_SENTINEL_AUTO_CONTAIN", "1")
    auth_db.execute("UPDATE response_rules SET threshold=2, hold_minutes=1")
    agent, token = identity(auth_db, "Timed")
    h = ready(client, token)
    denied(client, h)
    auth_db.execute("UPDATE tool_calls SET created_at=?", (timestamp(-120),))
    assert "sentinelContained" not in denied(client, h)
    assert denied(client, h)["sentinelContained"]
    if disabled:
        owner = agents.get_agent(auth_db, agent)["owner_id"]
        agents.set_status(auth_db, owner, agent, False)
    monkeypatch.delenv("MCP_SENTINEL_AUTO_CONTAIN")
    assert not agents.get_agent(auth_db, agent)["is_active"]
    auth_db.execute("UPDATE agent_holds SET until_at=?", (timestamp(-1),))
    assert agents.get_agent(auth_db, agent)["is_active"] is not disabled
    assert rpc(client, h, "tools/list").status_code == 401
