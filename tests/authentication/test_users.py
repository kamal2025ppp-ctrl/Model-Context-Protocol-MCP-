"""User administration integration and authorization regression tests."""

import json

import pytest
from fastapi.testclient import TestClient

from app.database.seed import ROLE_PERMISSIONS
from app.main import create_app

ORIGIN = "http://127.0.0.1:8000"
PASSWORD = "local-test-password-123"
PREFIX = "/api/v1"


def login(client, username="admin", password=PASSWORD):
    return client.post(
        PREFIX + "/auth/login",
        headers={"Origin": ORIGIN},
        json={"username": username, "password": password},
    )


def headers(client):
    return {"Origin": ORIGIN, "X-CSRF-Token": client.cookies["sentinel_csrf"]}


def create(client, username="auditor", role="AUDITOR", name="Test user"):
    return client.post(
        PREFIX + "/users",
        headers=headers(client),
        json={"username": username, "display_name": name, "password": PASSWORD, "role": role},
    )


def test_protected_routes_without_session(client):
    for path in ("/users", "/roles", "/permissions", "/users/1", "/users/1/sessions"):
        assert client.get(PREFIX + path).status_code == 401


def test_create_normalization_and_secret_redaction(client, auth_db):
    assert login(client).status_code == 200
    response = create(client, " AUDITOR ", name="  Test auditor  ")
    assert response.status_code == 201
    user = response.json()
    assert user["username"] == "auditor"
    assert user["display_name"] == "Test auditor"
    assert user["role"] == "AUDITOR"
    assert user["is_active"] is True
    assert "password_hash" not in user
    assert PASSWORD not in response.text
    assert client.get(f"{PREFIX}/users/{user['id']}").json() == user
    row = auth_db.execute("SELECT password_hash FROM users WHERE id=?", (user["id"],)).fetchone()
    assert row[0].startswith("scrypt$v1$")
    assert PASSWORD not in row[0]
    logs = json.dumps([dict(row) for row in auth_db.execute("SELECT * FROM audit_logs")])
    assert PASSWORD not in logs
    assert row[0] not in logs
    assert "USER_CREATED" in logs


def test_create_validation_and_duplicate(client):
    assert login(client).status_code == 200
    assert create(client).status_code == 201
    assert create(client, "AUDITOR").status_code == 409
    assert create(client, "invalid name").status_code == 422
    assert create(client, "new-user", "ROOT").status_code == 422
    response = client.post(
        PREFIX + "/users",
        headers=headers(client),
        json={
            "username": "new-user",
            "display_name": "New",
            "password": PASSWORD,
            "role": "AUDITOR",
            "is_active": True,
        },
    )
    assert response.status_code == 422


def test_search_filter_sort_pagination(client):
    assert login(client).status_code == 200
    assert create(client, "alpha", "AUDITOR", "Search Alpha").status_code == 201
    assert create(client, "bravo", "APPROVER", "Search Bravo").status_code == 201
    assert create(client, "charlie", "AUDITOR", "Search Charlie").status_code == 201
    response = client.get(
        PREFIX + "/users",
        params={"search": "SEARCH", "role": "AUDITOR", "sort": "username_asc", "limit": 1},
    )
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert response.json()["items"][0]["username"] == "alpha"
    response = client.get(
        PREFIX + "/users",
        params={"role": "AUDITOR", "sort": "username_asc", "offset": 1, "limit": 1},
    )
    assert response.json()["items"][0]["username"] == "charlie"
    assert client.get(PREFIX + "/users?limit=101").status_code == 422
    assert client.get(PREFIX + "/users?sort=bad").status_code == 422
    response = client.get(PREFIX + "/users", params={"search": "' OR 1=1 --"})
    assert response.json()["total"] == 0


@pytest.mark.parametrize("role", ["SECURITY_ADMIN", "APPROVER", "AUDITOR", "OPERATOR"])
def test_non_admin_roles_denied(client, auth_path, role):
    assert login(client).status_code == 200
    result = create(client, "other", role)
    assert result.status_code == 201
    target = result.json()["id"]
    with TestClient(create_app(auth_path, ORIGIN), base_url=ORIGIN) as other:
        assert login(other, "other").status_code == 200
        for path in ("/users", "/roles", "/permissions", f"/users/{target}/sessions"):
            assert other.get(PREFIX + path).status_code == 403
        assert create(other, "intruder", "SYSTEM_ADMIN").status_code == 403
        response = other.patch(
            f"{PREFIX}/users/{target}", headers=headers(other), json={"role": "SYSTEM_ADMIN"}
        )
        assert response.status_code == 403
        response = other.patch(
            f"{PREFIX}/users/{target}/status", headers=headers(other), json={"is_active": False}
        )
        assert response.status_code == 403
        assert (
            other.post(
                f"{PREFIX}/users/{target}/sessions/revoke", headers=headers(other)
            ).status_code
            == 403
        )


def test_csrf_required_for_user_writes(client):
    assert login(client).status_code == 200
    body = {"username": "other", "display_name": "Other", "password": PASSWORD, "role": "AUDITOR"}
    assert client.post(PREFIX + "/users", json=body).status_code == 403
    response = client.post(PREFIX + "/users", headers={"Origin": ORIGIN}, json=body)
    assert response.status_code == 403
    response = client.post(
        PREFIX + "/users",
        headers={**headers(client), "Origin": "https://example.invalid"},
        json=body,
    )
    assert response.status_code == 403


def test_last_admin_protected(client):
    assert login(client).status_code == 200
    admin_id = client.get(PREFIX + "/auth/me").json()["id"]
    response = client.patch(
        f"{PREFIX}/users/{admin_id}/status", headers=headers(client), json={"is_active": False}
    )
    assert response.status_code == 409
    assert response.json()["error"] == "LAST_ACTIVE_ADMIN"
    response = client.patch(
        f"{PREFIX}/users/{admin_id}", headers=headers(client), json={"role": "AUDITOR"}
    )
    assert response.status_code == 409
    assert client.get(PREFIX + "/auth/me").status_code == 200


def test_role_change_revokes_sessions(client, auth_path):
    assert login(client).status_code == 200
    target = create(client).json()["id"]
    with TestClient(create_app(auth_path, ORIGIN), base_url=ORIGIN) as other:
        assert login(other, "auditor").status_code == 200
        response = client.patch(
            f"{PREFIX}/users/{target}", headers=headers(client), json={"role": "APPROVER"}
        )
        assert response.status_code == 200
        assert response.json()["role"] == "APPROVER"
        assert other.get(PREFIX + "/auth/me").status_code == 401
        assert login(other, "auditor").status_code == 200
        assert other.get(PREFIX + "/auth/me").json()["role"] == "APPROVER"


def test_disable_reenable_and_session_management(client, auth_path):
    assert login(client).status_code == 200
    target = create(client).json()["id"]
    with TestClient(create_app(auth_path, ORIGIN), base_url=ORIGIN) as other:
        assert login(other, "auditor").status_code == 200
        assert login(other, "auditor").status_code == 200
        response = client.get(f"{PREFIX}/users/{target}/sessions?limit=1")
        assert response.status_code == 200
        assert response.json()["total"] == 2
        assert "token_hash" not in response.text
        response = client.post(f"{PREFIX}/users/{target}/sessions/revoke", headers=headers(client))
        assert response.json()["revoked"] == 2
        assert other.get(PREFIX + "/auth/me").status_code == 401
        assert login(other, "auditor").status_code == 200
        path = f"{PREFIX}/users/{target}/status"
        response = client.patch(path, headers=headers(client), json={"is_active": False})
        assert response.status_code == 200
        assert other.get(PREFIX + "/auth/me").status_code == 401
        assert login(other, "auditor").status_code == 401
        assert client.get(PREFIX + "/users?active=false").json()["total"] == 1
        response = client.patch(path, headers=headers(client), json={"is_active": True})
        assert response.status_code == 200
        assert other.get(PREFIX + "/auth/me").status_code == 401
        assert login(other, "auditor").status_code == 200


def test_update_and_strict_patch(client):
    assert login(client).status_code == 200
    target = create(client).json()["id"]
    path = f"{PREFIX}/users/{target}"
    for body in ({}, {"role": None}, {"password_hash": "fake"}, {"is_active": False}):
        assert client.patch(path, headers=headers(client), json=body).status_code == 422
    response = client.patch(path, headers=headers(client), json={"display_name": "Updated"})
    assert response.json()["display_name"] == "Updated"
    response = client.patch(path, headers=headers(client), json={"username": "ADMIN"})
    assert response.status_code == 409
    assert client.get(PREFIX + "/users/999999").status_code == 404
    response = client.patch(path + "/status", headers=headers(client), json={"is_active": "false"})
    assert response.status_code == 422


def test_role_catalog_and_fixed_matrix(client):
    assert login(client).status_code == 200
    roles = client.get(PREFIX + "/roles").json()["items"]
    assert {role["code"] for role in roles} == set(ROLE_PERMISSIONS)
    for role in roles:
        result = client.get(f"{PREFIX}/roles/{role['id']}/permissions").json()
        assert {item["code"] for item in result["items"]} == ROLE_PERMISSIONS[role["code"]]
    result = client.get(PREFIX + "/permissions").json()
    assert {item["code"] for item in result["items"]} == set().union(*ROLE_PERMISSIONS.values())
    assert client.put(PREFIX + "/roles/1/permissions", headers=headers(client)).status_code == 405


def test_unapproved_database_grant_cannot_widen_role(client, auth_path, auth_db):
    assert login(client).status_code == 200
    assert create(client).status_code == 201
    auth_db.execute(
        """INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id,p.id FROM roles r,permissions p
        WHERE r.code='AUDITOR' AND p.code='users.manage'"""
    )
    with TestClient(create_app(auth_path, ORIGIN), base_url=ORIGIN) as other:
        assert login(other, "auditor").status_code == 200
        assert other.get(PREFIX + "/users").status_code == 403
        assert "users.manage" not in other.get(PREFIX + "/auth/me").json()["permissions"]


def test_missing_database_grant_denies_access(client, auth_db):
    assert login(client).status_code == 200
    auth_db.execute(
        """DELETE FROM role_permissions WHERE role_id=(SELECT id FROM roles
        WHERE code='SYSTEM_ADMIN') AND permission_id=(SELECT id FROM permissions
        WHERE code='users.manage')"""
    )
    assert client.get(PREFIX + "/users").status_code == 403
