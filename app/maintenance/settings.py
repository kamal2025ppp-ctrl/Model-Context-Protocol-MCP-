"""Explicit runtime setting contracts; static hard caps cannot be changed over HTTP."""

import json

from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.database.seed import DEFAULT_SETTINGS
from app.discovery.definitions import canonical_json, fingerprint

RANGES = {
    "max_response_bytes": (1024, 262144),
    "tool_timeout_seconds": (1, 10),
    "approval_ttl_seconds": (1, 300),
    "agent_credential_ttl_seconds": (1, 86400),
    "admin_session_ttl_seconds": (1, 1800),
    "retention_days": (7, 365),
    "expired_session_retention_days": (1, 30),
    "daily_backup_count": (1, 30),
}


def validate_value(key, value):
    if key not in RANGES:
        raise AuthError(422, "SETTING_NOT_EDITABLE")
    lower, upper = RANGES[key]
    if type(value) is not int or not lower <= value <= upper:
        raise AuthError(422, "SETTING_OUT_OF_RANGE")
    return value


def read_value(db, key):
    row = db.execute("SELECT value_json FROM system_settings WHERE key=?", (key,)).fetchone()
    try:
        return validate_value(key, json.loads(row[0]) if row else None)
    except (AuthError, ValueError, TypeError) as error:
        raise AuthError(503, "SETTING_INVALID") from error


def snapshot(db):
    rows = {row["key"]: row for row in db.execute("SELECT * FROM system_settings")}
    items = []
    for key, default in DEFAULT_SETTINGS.items():
        row = rows.get(key)
        editable = key in RANGES
        stored = json.loads(row["value_json"]) if row else None
        valid = (
            type(stored) is int and RANGES[key][0] <= stored <= RANGES[key][1]
            if editable
            else type(stored) is int and stored == default
        )
        effective = stored if editable and valid else default if not editable else None
        items.append(
            {
                "key": key,
                "value": stored if type(stored) is int else None,
                "effective_value": effective,
                "default": default,
                "editable": editable,
                "minimum": RANGES[key][0] if editable else default,
                "maximum": RANGES[key][1] if editable else default,
                "valid": valid,
                "updated_by": row["updated_by"] if row else None,
                "updated_at": row["updated_at"] if row else None,
            }
        )
    return {"items": items, "revision": fingerprint(items)}


def update(db, actor, revision, values):
    current = snapshot(db)
    if current["revision"] != revision:
        raise AuthError(409, "SETTINGS_CHANGED")
    for key, value in values.items():
        validate_value(key, value)
    changed = []
    for key, value in sorted(values.items()):
        old = next(item["value"] for item in current["items"] if item["key"] == key)
        if old != value:
            db.execute(
                """INSERT INTO system_settings(key,value_json,updated_by,updated_at)
                VALUES (?,?,?,?) ON CONFLICT(key) DO UPDATE SET
                value_json=excluded.value_json,updated_by=excluded.updated_by,
                updated_at=excluded.updated_at""",
                (key, canonical_json(value), actor, timestamp()),
            )
            changed.append(key)
    db.execute(
        """INSERT INTO audit_logs
        (user_id,event_code,outcome,details_json,created_at)
        VALUES (?,'SETTINGS_UPDATED','SUCCESS',?,?)""",
        (actor, canonical_json({"settings": changed}), timestamp()),
    )
    return snapshot(db)
