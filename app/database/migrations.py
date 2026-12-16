"""Ordered, checksummed SQL migrations applied in one write transaction."""

import hashlib
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from app.database.connection import transaction

DEFAULT_DIRECTORY = Path(__file__).resolve().parents[2] / "migrations"
NAME = re.compile(r"(\d{3})_[a-z][a-z0-9_]*\.sql")


def _statements(source: str):
    pending = ""
    for line in source.splitlines(keepends=True):
        pending += line
        if sqlite3.complete_statement(pending):
            yield pending
            pending = ""
    if pending.strip():
        raise ValueError("Incomplete migration statement")


@contextmanager
def _migration_transaction(db, rebuild_roles):
    # SQLite's documented table-rebuild procedure requires disabling FK enforcement
    # on this private migration connection before BEGIN. Validate before commit.
    if db.in_transaction:
        raise RuntimeError("Nested transactions are not supported")
    if rebuild_roles:
        db.execute("PRAGMA foreign_keys = OFF")
    try:
        with transaction(db, write=True):
            yield
    finally:
        if rebuild_roles:
            db.execute("PRAGMA foreign_keys = ON")
            if db.execute("PRAGMA foreign_keys").fetchone()[0] != 1:
                raise RuntimeError("SQLite foreign key enforcement is required")


def migrate(db: sqlite3.Connection, directory: Path = DEFAULT_DIRECTORY) -> list[int]:
    """Apply trusted repository SQL only; refuse missing or changed history."""
    scripts = []
    for path in sorted(directory.glob("*.sql")):
        match = NAME.fullmatch(path.name)
        if match is None:
            raise ValueError(f"Invalid migration name: {path.name}")
        raw = path.read_bytes()
        # Normalize checkout line endings to preserve hashes across supported OSes.
        raw = raw.replace(b"\r\n", b"\n")
        scripts.append((int(match[1]), path.name, hashlib.sha256(raw).hexdigest(), raw.decode()))
    if not scripts or [item[0] for item in scripts] != list(range(1, len(scripts) + 1)):
        raise ValueError("Migration versions must start at 001 and be contiguous")

    applied = []
    rebuild_roles = any(item[1] == "009_operator_role.sql" for item in scripts)
    with _migration_transaction(db, rebuild_roles):
        db.execute(
            """CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                filename TEXT NOT NULL UNIQUE,
                checksum TEXT NOT NULL,
                applied_at TEXT NOT NULL
            ) STRICT"""
        )
        history = {
            row[0]: (row[1], row[2])
            for row in db.execute("SELECT version, filename, checksum FROM schema_migrations")
        }
        expected = {item[0]: (item[1], item[2]) for item in scripts}
        if sorted(history) != list(range(1, len(history) + 1)):
            raise RuntimeError("Migration history is not contiguous")
        if any(expected.get(number) != metadata for number, metadata in history.items()):
            raise RuntimeError("Applied migration is missing or changed")

        for number, filename, checksum, source in scripts:
            if number in history:
                continue
            for statement in _statements(source):
                db.execute(statement)
            db.execute(
                "INSERT INTO schema_migrations VALUES (?, ?, ?, strftime('%Y-%m-%dT%H:%M:%fZ','now'))",
                (number, filename, checksum),
            )
            applied.append(number)
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise RuntimeError("Migration violates foreign keys")
    return applied
