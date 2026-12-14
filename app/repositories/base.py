"""Shared parameter binding primitives for trusted SQL in future repositories."""

import sqlite3
from collections.abc import Mapping, Sequence

Parameters = Sequence[object] | Mapping[str, object]


def fetch_one(db: sqlite3.Connection, sql: str, parameters: Parameters = ()) -> sqlite3.Row | None:
    return db.execute(sql, parameters).fetchone()


def fetch_all(db: sqlite3.Connection, sql: str, parameters: Parameters = ()) -> list[sqlite3.Row]:
    return db.execute(sql, parameters).fetchall()
