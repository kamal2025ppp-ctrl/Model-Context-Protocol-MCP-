"""User administration on caller-authorized SQLite transactions."""

import sqlite3

from app.audit.users import record_user_change
from app.authentication.bootstrap import USERNAME, normalize_username
from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.schemas.users import UserSort
from app.services.agents import invalidate

PUBLIC_FIELDS = """u.id, u.username, u.display_name, u.is_active, u.created_at,
r.id AS role_id, r.code AS role"""
USER_JOIN = " FROM users u JOIN roles r ON r.id=u.role_id"
SORT_SQL = {
    UserSort.ID_ASC: "u.id ASC",
    UserSort.ID_DESC: "u.id DESC",
    UserSort.USERNAME_ASC: "u.username ASC, u.id ASC",
    UserSort.USERNAME_DESC: "u.username DESC, u.id DESC",
    UserSort.CREATED_ASC: "u.created_at ASC, u.id ASC",
    UserSort.CREATED_DESC: "u.created_at DESC, u.id DESC",
}


def normalized_identity(username: str, display_name: str) -> tuple[str, str]:
    username = normalize_username(username)
    display_name = display_name.strip()
    if not USERNAME.fullmatch(username) or not 1 <= len(display_name) <= 100:
        raise AuthError(422, "INVALID_USER_IDENTITY")
    return username, display_name


def _public(row: sqlite3.Row) -> dict:
    result = dict(row)
    result["is_active"] = bool(result["is_active"])
    return result


def get_user(db: sqlite3.Connection, user_id: int) -> dict:
    row = db.execute(
        "SELECT " + PUBLIC_FIELDS + USER_JOIN + " WHERE u.id=?",
        (user_id,),
    ).fetchone()
    if row is None:
        raise AuthError(404, "USER_NOT_FOUND")
    return _public(row)


def list_users(
    db: sqlite3.Connection,
    *,
    offset: int,
    limit: int,
    search: str | None,
    role: str | None,
    active: bool | None,
    sort: UserSort,
) -> dict:
    conditions = []
    args = []
    if search:
        conditions.append(
            "(instr(lower(u.username), lower(?))>0 OR instr(lower(u.display_name), lower(?))>0)"
        )
        args.extend([search.strip(), search.strip()])
    if role is not None:
        conditions.append("r.code=?")
        args.append(role)
    if active is not None:
        conditions.append("u.is_active=?")
        args.append(int(active))
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    total = db.execute("SELECT count(*)" + USER_JOIN + where, args).fetchone()[0]
    rows = db.execute(
        "SELECT "
        + PUBLIC_FIELDS
        + USER_JOIN
        + where
        + " ORDER BY "
        + SORT_SQL[sort]
        + " LIMIT ? OFFSET ?",
        (*args, limit, offset),
    )
    return {
        "items": [_public(row) for row in rows],
        "total": total,
        "offset": offset,
        "limit": limit,
    }


def _role_id(db: sqlite3.Connection, role: str) -> int:
    row = db.execute("SELECT id FROM roles WHERE code=?", (role,)).fetchone()
    if row is None:
        raise AuthError(422, "ROLE_INVALID")
    return row[0]


def _check_username(db: sqlite3.Connection, username: str, exclude: int = 0) -> None:
    row = db.execute(
        "SELECT id FROM users WHERE lower(username)=? AND id<>?", (username, exclude)
    ).fetchone()
    if row is not None:
        raise AuthError(409, "USERNAME_EXISTS")


def _protect_last_admin(db: sqlite3.Connection, old: dict, new_role: str, new_active: bool) -> None:
    if old["role"] != "SYSTEM_ADMIN" or not old["is_active"]:
        return
    if new_role == "SYSTEM_ADMIN" and new_active:
        return
    remaining = db.execute(
        """SELECT count(*) FROM users u JOIN roles r ON r.id=u.role_id
        WHERE r.code='SYSTEM_ADMIN' AND u.is_active=1 AND u.id<>?""",
        (old["id"],),
    ).fetchone()[0]
    if remaining == 0:
        raise AuthError(409, "LAST_ACTIVE_ADMIN")


def _revoke_sessions(db: sqlite3.Connection, user_id: int) -> int:
    return db.execute(
        "UPDATE admin_sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
        (timestamp(), user_id),
    ).rowcount


def create_user(
    db: sqlite3.Connection,
    actor_id: int,
    username: str,
    display_name: str,
    encoded_password: str,
    role: str,
) -> dict:
    username, display_name = normalized_identity(username, display_name)
    _check_username(db, username)
    role_id = _role_id(db, role)
    user_id = db.execute(
        """INSERT INTO users
        (role_id, username, display_name, password_hash, is_active, created_at)
        VALUES (?, ?, ?, ?, 1, ?)""",
        (role_id, username, display_name, encoded_password, timestamp()),
    ).lastrowid
    record_user_change(db, actor_id, user_id, "USER_CREATED", {"role": role})
    return get_user(db, user_id)


def update_user(db: sqlite3.Connection, actor_id: int, user_id: int, changes: dict) -> dict:
    old = get_user(db, user_id)
    username, display_name = normalized_identity(
        changes.get("username", old["username"]),
        changes.get("display_name", old["display_name"]),
    )
    role = changes.get("role", old["role"])
    _protect_last_admin(db, old, role, old["is_active"])
    _check_username(db, username, user_id)
    role_id = _role_id(db, role)
    db.execute(
        "UPDATE users SET username=?, display_name=?, role_id=? WHERE id=?",
        (username, display_name, role_id, user_id),
    )
    revoked = 0
    if username != old["username"] or role != old["role"]:
        revoked = _revoke_sessions(db, user_id)
    record_user_change(
        db,
        actor_id,
        user_id,
        "USER_UPDATED",
        {"fields": sorted(changes), "old_role": old["role"], "new_role": role, "revoked": revoked},
    )
    return get_user(db, user_id)


def set_status(db: sqlite3.Connection, actor_id: int, user_id: int, active: bool) -> dict:
    old = get_user(db, user_id)
    _protect_last_admin(db, old, old["role"], active)
    db.execute("UPDATE users SET is_active=? WHERE id=?", (int(active), user_id))
    revoked = _revoke_sessions(db, user_id) if active != old["is_active"] or not active else 0
    if not active:
        agent_ids = db.execute("SELECT id FROM agents WHERE owner_id=?", (user_id,)).fetchall()
        for agent in agent_ids:
            invalidate(db, agent[0])
    record_user_change(
        db, actor_id, user_id, "USER_STATUS_CHANGED", {"is_active": active, "revoked": revoked}
    )
    return get_user(db, user_id)


def list_sessions(
    db: sqlite3.Connection, user_id: int, current_id: int, offset: int, limit: int
) -> dict:
    get_user(db, user_id)
    total = db.execute(
        "SELECT count(*) FROM admin_sessions WHERE user_id=?", (user_id,)
    ).fetchone()[0]
    rows = db.execute(
        """SELECT id, expires_at, revoked_at FROM admin_sessions WHERE user_id=?
        ORDER BY id DESC LIMIT ? OFFSET ?""",
        (user_id, limit, offset),
    )
    now = timestamp()
    items = []
    for row in rows:
        item = dict(row)
        item["active"] = item["revoked_at"] is None and item["expires_at"] > now
        item["current"] = item["id"] == current_id
        items.append(item)
    return {"items": items, "total": total, "offset": offset, "limit": limit}


def revoke_all(db: sqlite3.Connection, actor_id: int, user_id: int) -> int:
    get_user(db, user_id)
    count = _revoke_sessions(db, user_id)
    record_user_change(db, actor_id, user_id, "USER_SESSIONS_REVOKED", {"revoked": count})
    return count
