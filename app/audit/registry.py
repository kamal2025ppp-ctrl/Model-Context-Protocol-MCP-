"""Registry audit events; callers supply only fixed codes and non-secret metadata."""

import json
import sqlite3

from app.authentication.tokens import timestamp


def record_registry(
    db: sqlite3.Connection,
    actor: int,
    kind: str,
    object_id: int,
    event: str,
    outcome: str = "SUCCESS",
) -> None:
    db.execute(
        """INSERT INTO audit_logs
        (user_id,event_code,object_ref,outcome,details_json,created_at)
        VALUES (?,?,?,?,?,?)""",
        (actor, event, f"{kind}:{object_id}", outcome, json.dumps({}), timestamp()),
    )
