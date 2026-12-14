"""Infrastructure smoke checks, not security or product acceptance tests."""

import sqlite3
from importlib.metadata import version

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

pytestmark = pytest.mark.infrastructure


def test_sqlite_foreign_keys_and_wal(tmp_path):
    db = sqlite3.connect(tmp_path / "smoke.sqlite3")
    try:
        assert db.execute("PRAGMA journal_mode=WAL").fetchone()[0] == "wal"
        db.execute("PRAGMA foreign_keys=ON")
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        db.execute("CREATE TABLE smoke (id INTEGER PRIMARY KEY)")
        db.execute("INSERT INTO smoke VALUES (1)")
        db.commit()
        assert db.execute("SELECT id FROM smoke").fetchone() == (1,)
        assert db.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    finally:
        db.close()


def test_fastapi_test_client():
    app = FastAPI()

    @app.get("/smoke")
    def smoke():
        return {"status": "ok"}

    with TestClient(app) as client:
        assert client.get("/smoke").json() == {"status": "ok"}
        assert "/smoke" in client.get("/openapi.json").json()["paths"]


def test_json_schema_draft_2020_12():
    schema = {"type": "integer", "minimum": 1}
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    assert validator.is_valid(1)
    assert not validator.is_valid("1")


def test_mcp_sdk_protocol_support():
    from mcp.shared.version import SUPPORTED_PROTOCOL_VERSIONS

    assert "2025-11-25" in SUPPORTED_PROTOCOL_VERSIONS
    assert version("mcp").split(".")[0] == "1"


def test_development_dependencies_installed():
    for name in ("pydantic-settings", "uvicorn", "locust", "ruff", "pytest-asyncio", "pytest-cov"):
        assert version(name)
