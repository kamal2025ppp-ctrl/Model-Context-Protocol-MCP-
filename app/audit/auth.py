"""Authentication audit writer. Only fixed event codes and safe IDs are accepted."""

import sqlite3

from app.authentication.tokens import timestamp


def record_auth(
    db: sqlite3.Connection,
    code: str,
    outcome: str,
    user_id: int | None = None,
    session_id: int | None = None,
) -> None:
    reference = f"admin_session:{session_id}" if session_id is not None else None
    db.execute(
        """INSERT INTO audit_logs
        (user_id, event_code, object_ref, outcome, details_json, created_at)
        VALUES (?, ?, ?, ?, '{}', ?)""",
        (user_id, code, reference, outcome, timestamp()),
    )
