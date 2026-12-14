"""Safe account-administration audit records; no passwords or session tokens."""

import json
import sqlite3

from app.authentication.tokens import timestamp


def record_user_change(
    db: sqlite3.Connection,
    actor_id: int,
    target_id: int,
    code: str,
    changes: dict,
) -> None:
    db.execute(
        """INSERT INTO audit_logs
        (user_id, event_code, object_ref, outcome, details_json, created_at)
        VALUES (?, ?, ?, 'SUCCESS', ?, ?)""",
        (
            actor_id,
            code,
            f"user:{target_id}",
            json.dumps(changes, sort_keys=True),
            timestamp(),
        ),
    )
