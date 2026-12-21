"""SQLite connection and transaction boundaries for the local service."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.audit.integrity import AuditConnection, digest

BUSY_TIMEOUT_MS = 5000


def connect(path: str | Path) -> sqlite3.Connection:
    """Open a disk database with enforced foreign keys; callers own the connection."""
    db = sqlite3.connect(
        Path(path),
        timeout=BUSY_TIMEOUT_MS / 1000,
        isolation_level=None,
        factory=AuditConnection,
    )
    try:
        db.row_factory = sqlite3.Row
        db.create_function("audit_digest", -1, digest, deterministic=True)
        db.create_function("audit_mutation", 0, lambda: db.audit_mutation)
        db.execute("PRAGMA recursive_triggers = ON")
        db.execute("PRAGMA foreign_keys = ON")
        db.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_MS}")
        db.execute("PRAGMA synchronous = FULL")
        if db.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
            raise RuntimeError("SQLite foreign key enforcement is required")
        if db.execute("PRAGMA journal_mode = WAL").fetchone()[0].lower() != "wal":
            raise RuntimeError("SQLite WAL is required")
        return db
    except BaseException:
        db.close()
        raise


@contextmanager
def transaction(db: sqlite3.Connection, *, write: bool = False) -> Iterator[sqlite3.Connection]:
    """One explicit transaction; nested transactions are intentionally rejected."""
    if db.in_transaction:
        raise RuntimeError("Nested transactions are not supported")
    db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
