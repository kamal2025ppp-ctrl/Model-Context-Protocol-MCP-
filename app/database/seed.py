"""Initial reference data only; never create accounts or grant privileges dynamically."""

import json
import sqlite3

from app.database.connection import transaction

# Fixed role boundaries; permission identifiers are the implementation contract.
ROLE_PERMISSIONS = {
    "SYSTEM_ADMIN": {
        "users.manage",
        "roles.read",
        "sessions.revoke",
        "agents.manage",
        "servers.manage",
        "tools.read",
        "events.read",
        "calls.read",
        "audit.read",
        "reports.read",
        "dashboard.read",
        "settings.manage",
        "backups.manage",
        "maintenance.run",
    },
    "SECURITY_ADMIN": {
        "servers.read",
        "tools.read",
        "tools.discover",
        "tools.review",
        "tools.disable",
        "policy.read",
        "policy.create",
        "policy.test",
        "policy.activate",
        "calls.read",
        "events.read",
        "events.review",
        "approvals.status",
        "audit.read",
        "reports.read",
        "dashboard.read",
    },
    "OPERATOR": {"servers.read", "servers.operate"},
    "APPROVER": {"approvals.read", "approvals.review"},
    "AUDITOR": {"calls.read", "events.read", "audit.read", "reports.read", "reports.export"},
}
ROLE_NAMES = {
    "SYSTEM_ADMIN": "System Administrator",
    "SECURITY_ADMIN": "Security Administrator",
    "OPERATOR": "System Operator",
    "APPROVER": "Approver",
    "AUDITOR": "Auditor",
}
DEFAULT_SETTINGS = {
    "max_request_bytes": 65536,
    "max_definition_bytes": 32768,
    "max_response_bytes": 262144,
    "max_json_depth": 16,
    "policy_timeout_seconds": 2,
    "tool_timeout_seconds": 10,
    "approval_ttl_seconds": 300,
    "agent_credential_ttl_seconds": 86400,
    "admin_session_ttl_seconds": 1800,
    "retention_days": 90,
    "expired_session_retention_days": 7,
    "daily_backup_count": 3,
}


def seed(db: sqlite3.Connection) -> None:
    """Idempotent initialization; preserve existing settings."""
    with transaction(db, write=True):
        for code, name in ROLE_NAMES.items():
            db.execute(
                "INSERT INTO roles (code, name) VALUES (?, ?) ON CONFLICT(code) DO NOTHING",
                (code, name),
            )
        for code in sorted(set().union(*ROLE_PERMISSIONS.values())):
            db.execute(
                "INSERT INTO permissions (code, description) VALUES (?, ?) "
                "ON CONFLICT(code) DO NOTHING",
                (code, code.replace(".", " ")),
            )
        for role, codes in ROLE_PERMISSIONS.items():
            for code in sorted(codes):
                db.execute(
                    """INSERT INTO role_permissions (role_id, permission_id)
                    SELECT roles.id, permissions.id FROM roles, permissions
                    WHERE roles.code = ? AND permissions.code = ?
                    ON CONFLICT(role_id, permission_id) DO NOTHING""",
                    (role, code),
                )
        for key, value in DEFAULT_SETTINGS.items():
            db.execute(
                """INSERT INTO system_settings (key, value_json, updated_at)
                VALUES (?, ?, strftime('%Y-%m-%dT%H:%M:%fZ','now'))
                ON CONFLICT(key) DO NOTHING""",
                (key, json.dumps(value)),
            )
