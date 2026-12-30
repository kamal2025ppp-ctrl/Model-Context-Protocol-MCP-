"""MCP agent registration and opaque credential lifecycle."""

import json
import sqlite3

from app.approvals.store import invalidate_agent
from app.audit.registry import record_registry
from app.authentication.errors import AuthError
from app.authentication.tokens import new_token, timestamp, token_hash

AVAILABLE = """a.is_active=1 AND NOT EXISTS (
    SELECT 1 FROM agent_holds h WHERE h.agent_id=a.id AND h.released_at IS NULL
    AND (h.until_at IS NULL OR h.until_at>strftime('%Y-%m-%dT%H:%M:%fZ','now')))"""
PUBLIC = f"""a.id,a.owner_id,a.name,a.expires_at,({AVAILABLE}) AS is_active,a.created_at,
u.is_active AS owner_active"""
JOIN = " FROM agents a JOIN users u ON u.id=a.owner_id"


def clean_name(name: str) -> str:
    result = name.strip()
    if not result or len(result) > 100 or any(ord(char) < 32 for char in result):
        raise AuthError(422, "NAME_INVALID")
    return result


def _owner(db: sqlite3.Connection, owner_id: int) -> None:
    row = db.execute("SELECT is_active FROM users WHERE id=?", (owner_id,)).fetchone()
    if row is None or not row[0]:
        raise AuthError(422, "OWNER_INVALID")


def _name_available(db: sqlite3.Connection, name: str, exclude: int = 0) -> None:
    if db.execute(
        "SELECT 1 FROM agents WHERE lower(name)=lower(?) AND id<>?", (name, exclude)
    ).fetchone():
        raise AuthError(409, "AGENT_NAME_EXISTS")


def _view(row: sqlite3.Row) -> dict:
    item = dict(row)
    item["is_active"] = bool(item["is_active"])
    item["owner_active"] = bool(item["owner_active"])
    item["credential_valid"] = (
        item["is_active"] and item["owner_active"] and item["expires_at"] > timestamp()
    )
    return item


def get_agent(db: sqlite3.Connection, agent_id: int) -> dict:
    row = db.execute("SELECT " + PUBLIC + JOIN + " WHERE a.id=?", (agent_id,)).fetchone()
    if row is None:
        raise AuthError(404, "AGENT_NOT_FOUND")
    return _view(row)


def list_agents(db: sqlite3.Connection, offset: int, limit: int, search: str | None) -> dict:
    where = " WHERE instr(lower(a.name),lower(?))>0" if search else ""
    args = (search.strip(),) if search else ()
    count = db.execute("SELECT count(*)" + JOIN + where, args).fetchone()[0]
    rows = db.execute(
        "SELECT " + PUBLIC + JOIN + where + " ORDER BY a.id DESC LIMIT ? OFFSET ?",
        (*args, limit, offset),
    )
    return {"items": [_view(row) for row in rows], "total": count, "offset": offset, "limit": limit}


def invalidate(db: sqlite3.Connection, agent_id: int) -> None:
    invalidate_agent(db, agent_id)
    db.execute(
        "UPDATE agents SET token_hash=?, expires_at=? WHERE id=?",
        (token_hash(new_token()), timestamp(), agent_id),
    )


def create_agent(db: sqlite3.Connection, actor: int, name: str, owner_id: int) -> dict:
    name = clean_name(name)
    _owner(db, owner_id)
    _name_available(db, name)
    now = timestamp()
    agent_id = db.execute(
        """INSERT INTO agents (owner_id,name,token_hash,expires_at,is_active,created_at)
        VALUES (?,?,?,?,1,?)""",
        (owner_id, name, token_hash(new_token()), now, now),
    ).lastrowid
    record_registry(db, actor, "agent", agent_id, "AGENT_CREATED")
    return get_agent(db, agent_id)


def update_agent(db: sqlite3.Connection, actor: int, agent_id: int, changes: dict) -> dict:
    old = get_agent(db, agent_id)
    name = clean_name(changes.get("name", old["name"]))
    owner_id = changes.get("owner_id", old["owner_id"])
    _owner(db, owner_id)
    _name_available(db, name, agent_id)
    db.execute("UPDATE agents SET name=?,owner_id=? WHERE id=?", (name, owner_id, agent_id))
    if owner_id != old["owner_id"]:
        invalidate(db, agent_id)
    record_registry(db, actor, "agent", agent_id, "AGENT_UPDATED")
    return get_agent(db, agent_id)


def set_status(db: sqlite3.Connection, actor: int, agent_id: int, active: bool) -> dict:
    old = get_agent(db, agent_id)
    if active:
        _owner(db, old["owner_id"])
        held = db.execute(
            """SELECT 1 FROM agent_holds WHERE agent_id=? AND released_at IS NULL
            AND (until_at IS NULL OR until_at>?)""",
            (agent_id, timestamp()),
        ).fetchone()
        if held:
            raise AuthError(409, "AGENT_CONTAINED")
    db.execute("UPDATE agents SET is_active=? WHERE id=?", (int(active), agent_id))
    if not active or active != old["is_active"]:
        invalidate(db, agent_id)
    record_registry(db, actor, "agent", agent_id, "AGENT_STATUS_CHANGED")
    return get_agent(db, agent_id)


def issue(db: sqlite3.Connection, actor: int, agent_id: int) -> dict:
    agent = get_agent(db, agent_id)
    if not agent["is_active"] or not agent["owner_active"]:
        raise AuthError(409, "AGENT_INACTIVE")
    row = db.execute(
        "SELECT value_json FROM system_settings WHERE key='agent_credential_ttl_seconds'"
    ).fetchone()
    ttl = json.loads(row[0]) if row else None
    if type(ttl) is not int or not 1 <= ttl <= 86400:
        raise AuthError(503, "AGENT_CONFIGURATION_INVALID")
    invalidate_agent(db, agent_id)
    token = new_token()
    expiry = timestamp(ttl)
    db.execute(
        "UPDATE agents SET token_hash=?,expires_at=? WHERE id=?",
        (token_hash(token), expiry, agent_id),
    )
    record_registry(db, actor, "agent", agent_id, "AGENT_CREDENTIAL_ISSUED")
    return {"agent_id": agent_id, "credential": token, "expires_at": expiry}


def revoke(db: sqlite3.Connection, actor: int, agent_id: int) -> dict:
    get_agent(db, agent_id)
    invalidate(db, agent_id)
    record_registry(db, actor, "agent", agent_id, "AGENT_CREDENTIAL_REVOKED")
    return get_agent(db, agent_id)


def require_agent(db: sqlite3.Connection, authorization: str | None) -> dict:
    """Authenticate every future MCP operation, independently of browser cookies."""
    scheme, _, credential = (authorization or "").partition(" ")
    digest = token_hash(credential) if scheme.lower() == "bearer" else None
    sql = (
        "SELECT "
        + PUBLIC
        + JOIN
        + f" WHERE a.token_hash=? AND a.expires_at>? AND u.is_active=1 AND {AVAILABLE}"
    )
    row = db.execute(sql, (digest, timestamp())).fetchone()
    if row is None:
        raise AuthError(401, "AGENT_CREDENTIAL_INVALID")
    return _view(row)


def activity(db: sqlite3.Connection, agent_id: int, offset: int, limit: int) -> dict:
    get_agent(db, agent_id)
    total = db.execute("SELECT count(*) FROM tool_calls WHERE agent_id=?", (agent_id,)).fetchone()[
        0
    ]
    rows = db.execute(
        """SELECT id,tool_name,decision,reason_code,execution_status,response_status,created_at
        FROM tool_calls WHERE agent_id=? ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?""",
        (agent_id, limit, offset),
    )
    return {"items": [dict(row) for row in rows], "total": total, "offset": offset, "limit": limit}
