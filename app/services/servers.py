"""Server registry persistence; launch parameters are never stored from API requests."""

import sqlite3

from app.approvals.store import invalidate_server
from app.audit.registry import record_registry
from app.authentication.errors import AuthError
from app.config.server_profiles import KEY
from app.mcp_adapter.stdio_pool import PROTOCOL
from app.services.agents import clean_name


def get_server(db: sqlite3.Connection, server_id: int) -> dict:
    row = db.execute("SELECT * FROM mcp_servers WHERE id=?", (server_id,)).fetchone()
    if row is None:
        raise AuthError(404, "SERVER_NOT_FOUND")
    item = dict(row)
    item["is_enabled"] = bool(item["is_enabled"])
    return item


def list_servers(db: sqlite3.Connection, offset: int, limit: int) -> dict:
    total = db.execute("SELECT count(*) FROM mcp_servers").fetchone()[0]
    ids = db.execute(
        "SELECT id FROM mcp_servers ORDER BY id DESC LIMIT ? OFFSET ?", (limit, offset)
    )
    return {
        "items": [get_server(db, row[0]) for row in ids],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


def _check_name(db: sqlite3.Connection, name: str, exclude: int = 0) -> None:
    if db.execute(
        "SELECT 1 FROM mcp_servers WHERE lower(name)=lower(?) AND id<>?", (name, exclude)
    ).fetchone():
        raise AuthError(409, "SERVER_NAME_EXISTS")


def create_server(db, actor: int, name: str, key: str, profiles: dict) -> dict:
    name = clean_name(name)
    if not KEY.fullmatch(key) or key not in profiles:
        raise AuthError(422, "PROFILE_NOT_APPROVED")
    _check_name(db, name)
    if db.execute("SELECT 1 FROM mcp_servers WHERE profile_key=?", (key,)).fetchone():
        raise AuthError(409, "PROFILE_ALREADY_REGISTERED")
    server_id = db.execute(
        """INSERT INTO mcp_servers (name,profile_key,protocol_version,is_enabled)
        VALUES (?,?,?,1)""",
        (name, key, PROTOCOL),
    ).lastrowid
    record_registry(db, actor, "server", server_id, "SERVER_CREATED")
    return get_server(db, server_id)


def update_server(db, actor: int, server_id: int, changes: dict) -> dict:
    old = get_server(db, server_id)
    name = clean_name(changes.get("name", old["name"]))
    enabled = changes.get("is_enabled", old["is_enabled"])
    _check_name(db, name, server_id)
    db.execute(
        "UPDATE mcp_servers SET name=?,is_enabled=? WHERE id=?", (name, int(enabled), server_id)
    )
    if not enabled:
        invalidate_server(db, server_id)
    record_registry(db, actor, "server", server_id, "SERVER_UPDATED")
    return get_server(db, server_id)
