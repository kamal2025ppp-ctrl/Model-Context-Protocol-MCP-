"""Bounded, persistent operations on synthetic laboratory records only."""

import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT / "data" / "tool_server.sqlite3"
WORKSPACE = "LAB001"
MAX_RECORDS = 1000
MAX_PAGE = 50
MAX_VALUE = 512
ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,64}", re.ASCII)
FIXTURES = (
    ("F001", "Inspection complete"),
    ("F002", "Awaiting review"),
    ("F003", "Restricted fixture"),
)


def identifier(value: str) -> str:
    if not isinstance(value, str) or not ID_PATTERN.fullmatch(value):
        raise ValueError("INVALID_RECORD_ID")
    return value


def content(value: str) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > MAX_VALUE:
        raise ValueError("INVALID_VALUE")
    return value


def workspace(value: str) -> None:
    if value != WORKSPACE:
        raise ValueError("UNKNOWN_WORKSPACE")


class Store:
    def __init__(self, path: Path = DEFAULT_DB):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                db.execute(
                    "CREATE TABLE records (record_id TEXT PRIMARY KEY, "
                    "value TEXT NOT NULL CHECK(length(value) BETWEEN 1 AND 512))"
                )
                db.executemany("INSERT INTO records VALUES (?,?)", FIXTURES)
                db.execute("PRAGMA user_version=1")
            elif version != 1:
                raise RuntimeError("UNSUPPORTED_DATABASE_VERSION")

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def read(self, record_id: str) -> dict:
        record_id = identifier(record_id)
        with self.connection() as db:
            row = db.execute(
                "SELECT record_id,value FROM records WHERE record_id=?", (record_id,)
            ).fetchone()
        if row is None:
            raise ValueError("RECORD_NOT_FOUND")
        return dict(row)

    def search(self, workspace_id: str, query: str, limit: int, offset: int) -> dict:
        workspace(workspace_id)
        if not isinstance(query, str) or len(query) > 128:
            raise ValueError("INVALID_QUERY")
        if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
            raise ValueError("INVALID_LIMIT")
        if type(offset) is not int or not 0 <= offset <= MAX_RECORDS:
            raise ValueError("INVALID_OFFSET")
        with self.connection() as db:
            db.execute("BEGIN")
            total = db.execute(
                "SELECT COUNT(*) FROM records WHERE instr(lower(value),lower(?))>0 OR "
                "instr(lower(record_id),lower(?))>0", (query, query)
            ).fetchone()[0]
            rows = db.execute(
                "SELECT record_id,value FROM records WHERE instr(lower(value),lower(?))>0 OR "
                "instr(lower(record_id),lower(?))>0 ORDER BY record_id LIMIT ? OFFSET ?",
                (query, query, limit, offset),
            ).fetchall()
        return {"workspace_id": workspace_id, "items": [dict(r) for r in rows],
                "total": total, "limit": limit, "offset": offset}

    def create(self, record_id: str, value: str) -> dict:
        record_id, value = identifier(record_id), content(value)
        with self.connection() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM records WHERE record_id=?", (record_id,)).fetchone():
                raise ValueError("RECORD_EXISTS")
            if db.execute("SELECT COUNT(*) FROM records").fetchone()[0] >= MAX_RECORDS:
                raise ValueError("RECORD_LIMIT")
            db.execute("INSERT INTO records VALUES (?,?)", (record_id, value))
        return {"record_id": record_id, "value": value}

    def update(self, record_id: str, value: str) -> dict:
        record_id, value = identifier(record_id), content(value)
        with self.connection() as db:
            result = db.execute("UPDATE records SET value=? WHERE record_id=?", (value, record_id))
            if result.rowcount != 1:
                raise ValueError("RECORD_NOT_FOUND")
        return {"record_id": record_id, "value": value}

    def delete(self, record_id: str) -> dict:
        record_id = identifier(record_id)
        with self.connection() as db:
            result = db.execute("DELETE FROM records WHERE record_id=?", (record_id,))
            if result.rowcount != 1:
                raise ValueError("RECORD_NOT_FOUND")
        return {"record_id": record_id, "deleted": True}

    def statistics(self, workspace_id: str) -> dict:
        workspace(workspace_id)
        with self.connection() as db:
            count = db.execute("SELECT COUNT(*) FROM records").fetchone()[0]
        return {"workspace_id": workspace_id, "record_count": count}

    def report(self, workspace_id: str) -> dict:
        return {"report_type": "inventory_summary", **self.statistics(workspace_id)}
