"""Agent and server registry integration tests."""

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp, token_hash
from app.database.manager import Database
from app.main import create_app
from app.services.agents import require_agent

ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "local-test-password-123"
PREFIX = "/api/v1"


def login(client, username="admin"):
    result = client.post(
        PREFIX + "/auth/login",
        headers={"Origin": ORIGIN},
        json={"username": username, "password": PASSWORD},
    )
    assert result.status_code == 200
    return result.json()["user"]["id"]


def headers(client):
    return {"Origin": ORIGIN, "X-CSRF-Token": client.cookies["sentinel_csrf"]}


def new_agent(client, owner, name="Fixture agent"):
    result = client.post(
        PREFIX + "/agents",
        headers=headers(client),
        json={"name": name, "owner_id": owner},
    )
    assert result.status_code == 201
    return result.json()


def issue(client, agent_id):
    result = client.post(f"{PREFIX}/agents/{agent_id}/credentials", headers=headers(client))
    assert result.status_code == 200
    return result.json()["credential"]


def authenticate(path, credential):
    with Database(path).session() as db:
        return require_agent(db, "Bearer " + credential)


def test_agent_credential_lifecycle(client, auth_path, auth_db):
    owner = login(client)
    agent = new_agent(client, owner)
    agent_id = agent["id"]
    assert not agent["credential_valid"]
    assert "token_hash" not in agent
    assert "credential" not in agent
    first = issue(client, agent_id)
    assert len(first) == 43
    assert authenticate(auth_path, first)["id"] == agent_id
    stored = auth_db.execute("SELECT token_hash FROM agents WHERE id=?", (agent_id,)).fetchone()[0]
    assert stored == token_hash(first)
    assert stored != first
    second = issue(client, agent_id)
    assert first != second
    with pytest.raises(AuthError, match="AGENT_CREDENTIAL_INVALID"):
        authenticate(auth_path, first)
    assert authenticate(auth_path, second)["id"] == agent_id
    detail = client.get(f"{PREFIX}/agents/{agent_id}")
    assert detail.json()["credential_valid"]
    assert second not in detail.text
    response = client.post(
        f"{PREFIX}/agents/{agent_id}/credentials/revoke", headers=headers(client)
    )
    assert response.status_code == 200
    assert not response.json()["credential_valid"]
    with pytest.raises(AuthError):
        authenticate(auth_path, second)
    logs = json.dumps([dict(row) for row in auth_db.execute("SELECT * FROM audit_logs")])
    assert first not in logs and second not in logs


def test_expired_disabled_and_wrong_scheme(client, auth_path, auth_db):
    agent = new_agent(client, login(client))
    agent_id = agent["id"]
    token = issue(client, agent_id)
    with Database(auth_path).session() as db, pytest.raises(AuthError):
        require_agent(db, "Basic " + token)
    auth_db.execute("UPDATE agents SET expires_at=? WHERE id=?", (timestamp(-1), agent_id))
    with pytest.raises(AuthError):
        authenticate(auth_path, token)
    token = issue(client, agent_id)
    url = f"{PREFIX}/agents/{agent_id}/status"
    response = client.patch(url, headers=headers(client), json={"is_active": False})
    assert response.status_code == 200
    with pytest.raises(AuthError):
        authenticate(auth_path, token)
    response = client.post(f"{PREFIX}/agents/{agent_id}/credentials", headers=headers(client))
    assert response.status_code == 409
    assert client.patch(url, headers=headers(client), json={"is_active": True}).status_code == 200
    with pytest.raises(AuthError):
        authenticate(auth_path, token)


def test_owner_disable_and_transfer(client, auth_path):
    admin = login(client)
    result = client.post(
        PREFIX + "/users",
        headers=headers(client),
        json={
            "username": "owner",
            "display_name": "Owner",
            "password": PASSWORD,
            "role": "AUDITOR",
        },
    )
    assert result.status_code == 201
    owner = result.json()["id"]
    agent_id = new_agent(client, owner)["id"]
    token = issue(client, agent_id)
    url = f"{PREFIX}/users/{owner}/status"
    response = client.patch(url, headers=headers(client), json={"is_active": False})
    assert response.status_code == 200
    with pytest.raises(AuthError):
        authenticate(auth_path, token)
    response = client.patch(url, headers=headers(client), json={"is_active": True})
    assert response.status_code == 200
    with pytest.raises(AuthError):
        authenticate(auth_path, token)
    token = issue(client, agent_id)
    response = client.patch(
        f"{PREFIX}/agents/{agent_id}", headers=headers(client), json={"owner_id": admin}
    )
    assert response.status_code == 200
    with pytest.raises(AuthError):
        authenticate(auth_path, token)


def test_agent_filters_and_validation(client):
    owner = login(client)
    new_agent(client, owner, "Alpha")
    new_agent(client, owner, "Beta")
    response = client.get(PREFIX + "/agents", params={"search": "ALPHA", "limit": 1})
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["name"] == "Alpha"
    response = client.post(
        PREFIX + "/agents",
        headers=headers(client),
        json={"name": "ALPHA", "owner_id": owner},
    )
    assert response.status_code == 409
    response = client.post(
        PREFIX + "/agents",
        headers=headers(client),
        json={"name": "Other", "owner_id": 999999},
    )
    assert response.status_code == 422
    response = client.post(
        PREFIX + "/agents",
        headers={"Origin": ORIGIN},
        json={"name": "Other", "owner_id": owner},
    )
    assert response.status_code == 403
    response = client.get(PREFIX + "/agents/1/activity")
    assert response.status_code == 200
    assert response.json()["total"] == 0


def test_agent_ttl_configuration_fail_closed(client, auth_db):
    owner = login(client)
    agent_id = new_agent(client, owner)["id"]
    auth_db.execute(
        "UPDATE system_settings SET value_json='86401' WHERE key='agent_credential_ttl_seconds'"
    )
    response = client.post(f"{PREFIX}/agents/{agent_id}/credentials", headers=headers(client))
    assert response.status_code == 503
    assert not client.get(f"{PREFIX}/agents/{agent_id}").json()["credential_valid"]


@pytest.fixture
def profile_path(tmp_path):
    script = Path(__file__).resolve().parents[1] / "fixtures" / "mcp_stdio_server.py"
    path = tmp_path / "profiles.json"
    path.write_text(
        json.dumps({"fixture": {"executable": sys.executable, "script": str(script)}}),
        encoding="utf-8",
    )
    return path


@pytest.fixture
def registry_client(auth_path, profile_path):
    with TestClient(create_app(auth_path, ORIGIN, profile_path), base_url=ORIGIN) as test:
        yield test


def test_server_real_stdio_connect_ping_disconnect(registry_client):
    client = registry_client
    login(client)
    response = client.post(
        PREFIX + "/servers",
        headers=headers(client),
        json={"name": "Fixture", "profile_key": "fixture"},
    )
    assert response.status_code == 201
    server_id = response.json()["id"]
    url = f"{PREFIX}/servers/{server_id}"
    assert response.json()["connection_state"] == "DISCONNECTED"
    response = client.post(url + "/connect", headers=headers(client))
    assert response.status_code == 200, response.text
    assert response.json()["connection_state"] == "CONNECTED"
    assert response.json()["protocol_version"] == "2025-11-25"
    response = client.post(url + "/test", headers=headers(client))
    assert response.status_code == 200, response.text
    assert response.json()["last_seen_at"]
    response = client.post(url + "/disconnect", headers=headers(client))
    assert response.status_code == 200
    assert response.json()["connection_state"] == "DISCONNECTED"
    response = client.patch(url, headers=headers(client), json={"is_enabled": False})
    assert response.json()["connection_state"] == "DISABLED"
    response = client.post(url + "/connect", headers=headers(client))
    assert response.status_code == 409


def test_server_unapproved_input_and_permissions(registry_client, auth_path, profile_path):
    client = registry_client
    login(client)
    url = PREFIX + "/servers"
    response = client.post(
        url, headers=headers(client), json={"name": "Bad", "profile_key": "unknown"}
    )
    assert response.status_code == 422
    response = client.post(
        url,
        headers=headers(client),
        json={"name": "Bad", "profile_key": "fixture", "command": "not-allowed"},
    )
    assert response.status_code == 422
    result = client.post(
        url, headers=headers(client), json={"name": "Good", "profile_key": "fixture"}
    )
    assert result.status_code == 201
    server_id = result.json()["id"]
    response = client.post(
        url, headers=headers(client), json={"name": "Duplicate", "profile_key": "fixture"}
    )
    assert response.status_code == 409
    response = client.post(
        PREFIX + "/users",
        headers=headers(client),
        json={
            "username": "security",
            "display_name": "Security",
            "password": PASSWORD,
            "role": "SECURITY_ADMIN",
        },
    )
    assert response.status_code == 201
    with TestClient(create_app(auth_path, ORIGIN, profile_path), base_url=ORIGIN) as other:
        login(other, "security")
        assert other.get(url).status_code == 200
        assert other.get(f"{url}/{server_id}/status").status_code == 200
        response = other.post(f"{url}/{server_id}/connect", headers=headers(other))
        assert response.status_code == 403
        assert other.get(PREFIX + "/agents").status_code == 403


def test_server_shutdown_closes_child(auth_path, profile_path):
    app = create_app(auth_path, ORIGIN, profile_path)
    with TestClient(app, base_url=ORIGIN) as client:
        login(client)
        response = client.post(
            PREFIX + "/servers",
            headers=headers(client),
            json={"name": "Fixture", "profile_key": "fixture"},
        )
        assert response.status_code == 201
        server_id = response.json()["id"]
        response = client.post(f"{PREFIX}/servers/{server_id}/connect", headers=headers(client))
        assert response.status_code == 200
    assert not app.state.stdio_pool.connections


def test_operator_can_operate_but_not_administer_servers(registry_client):
    client = registry_client
    login(client)
    url = PREFIX + "/servers"
    result = client.post(
        url, headers=headers(client), json={"name": "Fixture", "profile_key": "fixture"}
    )
    assert result.status_code == 201
    server = f"{url}/{result.json()['id']}"
    result = client.post(
        PREFIX + "/users",
        headers=headers(client),
        json={
            "username": "operator",
            "display_name": "Operator",
            "password": PASSWORD,
            "role": "OPERATOR",
        },
    )
    assert result.status_code == 201
    login(client, "operator")
    assert client.get(url).status_code == 200
    assert client.get(url + "/overview").json()["total"] == 1
    assert client.get(server).status_code == 200
    assert client.post(server + "/connect", headers=headers(client)).status_code == 200
    assert client.post(server + "/test", headers=headers(client)).status_code == 200
    assert client.post(server + "/disconnect", headers=headers(client)).status_code == 200
    assert (
        client.patch(server, headers=headers(client), json={"is_enabled": False}).status_code == 403
    )
    assert (
        client.post(
            url, headers=headers(client), json={"name": "Other", "profile_key": "fixture"}
        ).status_code
        == 403
    )
    for path in ("/users", "/agents", "/policies", "/approvals", "/audit", "/dashboard/overview"):
        assert client.get(PREFIX + path).status_code == 403
