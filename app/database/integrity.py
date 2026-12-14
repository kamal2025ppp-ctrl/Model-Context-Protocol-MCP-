"""Explicit integrity checks for initialization and maintenance."""

import sqlite3


def check_integrity(db: sqlite3.Connection) -> None:
    results = [row[0] for row in db.execute("PRAGMA integrity_check")]
    if results != ["ok"]:
        raise RuntimeError("Database integrity check failed")
    if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise RuntimeError("Database foreign key check failed")
