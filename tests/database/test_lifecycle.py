import json
import shutil
import sqlite3
from contextlib import closing

import pytest

from app.database.backup import backup, restore_to_new_database
from app.database.connection import connect, transaction
from app.database.initializer import initialize
from app.database.integrity import check_integrity
from app.database.manager import Database
from app.database.migrations import DEFAULT_DIRECTORY, migrate
from app.database.seed import DEFAULT_SETTINGS, ROLE_PERMISSIONS
from app.repositories.base import fetch_one


def test_connection_settings(database_path):
    with closing(connect(database_path)) as db:
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
        assert db.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
        check_integrity(db)


def test_initialize_and_reinitialize(tmp_path):
    path = tmp_path / "new.sqlite3"
    assert initialize(path) == list(range(1, 16))
    assert initialize(path) == []
    with closing(connect(path)) as db:
        assert db.execute("SELECT count(*) FROM schema_migrations").fetchone()[0] == 15


def test_seed_only_reference_data(db):
    actual = {}
    for row in db.execute(
        """SELECT r.code, p.code FROM role_permissions rp
        JOIN roles r ON r.id = rp.role_id JOIN permissions p ON p.id = rp.permission_id"""
    ):
        actual.setdefault(row[0], set()).add(row[1])
    assert actual == ROLE_PERMISSIONS
    settings = {
        row[0]: json.loads(row[1])
        for row in db.execute("SELECT key, value_json FROM system_settings")
    }
    assert settings == DEFAULT_SETTINGS
    for table in (
        "users",
        "agents",
        "admin_sessions",
        "tools",
        "mcp_servers",
        "tool_definitions",
        "security_policies",
        "tool_calls",
        "approval_requests",
        "security_events",
        "audit_logs",
    ):
        assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0


def test_transaction_rolls_back(database_path):
    manager = Database(database_path)
    with pytest.raises(RuntimeError, match="abort"):
        with manager.session(write=True) as db:
            db.execute("UPDATE system_settings SET value_json='45' WHERE key='retention_days'")
            raise RuntimeError("abort")
    with manager.session() as db:
        value = db.execute(
            "SELECT value_json FROM system_settings WHERE key='retention_days'"
        ).fetchone()[0]
        assert value == "90"


def test_nested_transaction_rejected(db):
    with transaction(db, write=True), pytest.raises(RuntimeError, match="Nested"):
        with transaction(db):
            pass


def test_update_preserves_data(database_path, tmp_path):
    directory = tmp_path / "migrations"
    shutil.copytree(DEFAULT_DIRECTORY, directory)
    (directory / "016_example.sql").write_text(
        "CREATE TABLE test_future (id INTEGER PRIMARY KEY);\n", encoding="utf-8"
    )
    with closing(connect(database_path)) as db:
        db.execute("UPDATE system_settings SET value_json='45' WHERE key='retention_days'")
        assert migrate(db, directory) == [16]
    assert initialize(database_path, directory) == []
    with closing(connect(database_path)) as db:
        value = db.execute(
            "SELECT value_json FROM system_settings WHERE key='retention_days'"
        ).fetchone()[0]
        assert value == "45"


def test_modified_migration_rejected(database_path, tmp_path):
    directory = tmp_path / "migrations"
    shutil.copytree(DEFAULT_DIRECTORY, directory)
    path = directory / "001_identity.sql"
    path.write_text(path.read_text(encoding="utf-8") + "\n-- changed\n", encoding="utf-8")
    with closing(connect(database_path)) as db:
        with pytest.raises(RuntimeError, match="missing or changed"):
            migrate(db, directory)


def test_failed_migration_is_atomic(tmp_path):
    directory = tmp_path / "migrations"
    directory.mkdir()
    (directory / "001_example.sql").write_text(
        "CREATE TABLE first (id INTEGER PRIMARY KEY);\n", encoding="utf-8"
    )
    (directory / "002_broken.sql").write_text("INVALID SQL;\n", encoding="utf-8")
    with closing(connect(tmp_path / "broken.sqlite3")) as db:
        with pytest.raises(sqlite3.OperationalError):
            migrate(db, directory)
        assert db.execute("SELECT name FROM sqlite_schema WHERE type='table'").fetchall() == []


def test_parameter_binding(db, records):
    payload = "' OR 1=1 --"
    assert fetch_one(db, "SELECT id FROM users WHERE username = ?", (payload,)) is None
    row = fetch_one(db, "SELECT id FROM users WHERE username = ?", ("fixture",))
    assert row is not None
    assert row[0] == records["user"]


def test_backup_and_restore(database_path, tmp_path):
    with closing(connect(database_path)) as db:
        db.execute("UPDATE system_settings SET value_json='45' WHERE key='retention_days'")
        snapshot = backup(database_path, tmp_path / "backup.sqlite3")
    restored = restore_to_new_database(snapshot, tmp_path / "restored.sqlite3")
    with closing(connect(restored)) as db:
        check_integrity(db)
        value = db.execute(
            "SELECT value_json FROM system_settings WHERE key='retention_days'"
        ).fetchone()[0]
        assert value == "45"
    with pytest.raises(FileExistsError):
        restore_to_new_database(snapshot, restored)
    with pytest.raises(ValueError):
        backup(database_path, database_path)


def test_operator_role_upgrade_preserves_existing_references(tmp_path):
    directory = tmp_path / "old_migrations"
    directory.mkdir()
    for path in sorted(DEFAULT_DIRECTORY.glob("*.sql"))[:8]:
        shutil.copy2(path, directory / path.name)
    with closing(connect(tmp_path / "old.sqlite3")) as db:
        assert migrate(db, directory) == list(range(1, 9))
        db.execute("INSERT INTO roles VALUES (7,'SYSTEM_ADMIN','Administrator')")
        db.execute("INSERT INTO users VALUES (1,7,'legacy','Legacy','test-hash',1,'2026-01-01')")
        assert migrate(db) == [9, 10, 11, 12, 13, 14, 15]
        assert db.execute("SELECT role_id FROM users WHERE id=1").fetchone()[0] == 7
        assert db.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert not db.execute("PRAGMA foreign_key_check").fetchall()
        db.execute("INSERT INTO roles VALUES (8,'OPERATOR','Operator')")
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO roles VALUES (9,'UNKNOWN','Unknown')")
