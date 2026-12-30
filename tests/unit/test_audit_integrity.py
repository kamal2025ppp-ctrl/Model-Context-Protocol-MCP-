"""Offline audit chain tests using isolated SQLite files and synthetic data."""

import shutil
import sqlite3
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from app.audit.checkpoint import create_checkpoint, inspect_database, read_checkpoint
from app.audit.integrity import allow_audit_mutation, verify
from app.database.backup import backup
from app.database.connection import connect
from app.database.initializer import initialize
from app.database.manager import Database
from app.database.migrations import DEFAULT_DIRECTORY, migrate


def append(db, code="TEST"):
    db.execute(
        """INSERT INTO audit_logs(event_code,outcome,details_json,created_at)
        VALUES (?,'SUCCESS','{}','2026-01-01')""",
        (code,),
    )


class TestAuditIntegrity(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.path = self.root / "audit.sqlite3"
        initialize(self.path)
        self.db = Database(self.path)

    def test_migration_preserves_existing_rows(self):
        path = self.root / "legacy.sqlite3"
        directory = self.root / "legacy"
        directory.mkdir()
        for source in sorted(DEFAULT_DIRECTORY.glob("*.sql"))[:10]:
            shutil.copy2(source, directory)
        with closing(connect(path)) as db:
            migrate(db, directory)
            append(db)
            expected = tuple(db.execute("SELECT * FROM audit_logs").fetchone())
            self.assertEqual(migrate(db), [11, 12, 13, 14, 15])
            self.assertEqual(tuple(db.execute("SELECT * FROM audit_logs").fetchone()), expected)
            self.assertEqual(verify(db)["status"], "VALID")

    def test_protected_changes_and_rollback(self):
        with self.db.session(write=True) as db:
            append(db)
            before = verify(db)
            for sql in (
                "UPDATE audit_logs SET outcome='DENY'",
                "DELETE FROM audit_logs",
                "DELETE FROM audit_chain",
                "UPDATE audit_chain SET row_hash='x'",
                "INSERT OR REPLACE INTO audit_logs SELECT * FROM audit_logs",
            ):
                with self.subTest(sql=sql), self.assertRaises(sqlite3.IntegrityError):
                    db.execute(sql)
            self.assertEqual(verify(db), before)
            with allow_audit_mutation(db, "correction"):
                db.execute("UPDATE audit_logs SET outcome='DENY'")
            with allow_audit_mutation(db, "retention"):
                db.execute("DELETE FROM audit_logs")
            self.assertEqual(verify(db)["checked_entries"], 4)
        with self.assertRaisesRegex(RuntimeError, "abort"), self.db.session(write=True) as db:
            append(db)
            raise RuntimeError("abort")
        with self.db.session() as db:
            self.assertEqual(verify(db)["status"], "VALID")
            self.assertEqual(verify(db)["checked_entries"], 4)

    def test_detect_row_tampering_with_recreated_trigger(self):
        for statement, suffix in (
            ("UPDATE audit_logs SET outcome='DENY'", "update"),
            ("DELETE FROM audit_logs", "delete"),
        ):
            with self.subTest(statement=statement):
                path = self.root / (suffix + ".sqlite3")
                initialize(path)
                with Database(path).session(write=True) as db:
                    append(db)
                    definitions = list(
                        db.execute(
                            "SELECT name,sql FROM sqlite_schema WHERE name IN (?,?)",
                            (f"audit_log_{suffix}_chain", f"audit_log_protect_{suffix}"),
                        )
                    )
                    for name, _ in definitions:
                        db.execute("DROP TRIGGER " + name)
                    db.execute(statement)
                    for _, sql in definitions:
                        db.execute(sql)
                    self.assertEqual(verify(db)["reason"], "AUDIT_ROW_CHANGED")

    def test_detect_chain_gap_and_missing_trigger(self):
        with self.db.session(write=True) as db:
            append(db)
            append(db)
            sql = db.execute(
                "SELECT sql FROM sqlite_schema WHERE name='audit_chain_no_delete'"
            ).fetchone()[0]
            db.execute("DROP TRIGGER audit_chain_no_delete")
            self.assertEqual(verify(db)["reason"], "AUDIT_SCHEMA_CHANGED")
            db.execute("DELETE FROM audit_chain WHERE seq=2")
            db.execute(sql)
            self.assertEqual(verify(db)["reason"], "AUDIT_CHAIN_CHANGED")

    def test_signed_checkpoint_rejects_rollback_wrong_key_and_modified_signature(self):
        before = backup(self.path, self.root / "old.sqlite3")
        with self.db.session(write=True) as db:
            append(db)
        key = b"K" * 32
        seal = self.root / "checkpoint.json"
        create_checkpoint(self.path, key, seal)
        checkpoint = read_checkpoint(seal, key)
        with self.assertRaises(ValueError):
            read_checkpoint(seal, b"X" * 32)
        self.assertEqual(inspect_database(before, checkpoint)["status"], "INVALID")
        with self.db.session(write=True) as db:
            append(db)
        self.assertTrue(inspect_database(self.path, checkpoint)["anchored"])
        with self.assertRaises(FileExistsError):
            create_checkpoint(self.path, key, seal, checkpoint)
        seal.write_text(seal.read_text().replace('"version": 1', '"version": 2'))
        with self.assertRaises(ValueError):
            read_checkpoint(seal, key)

    def test_concurrent_writers(self):
        def insert(number):
            with self.db.session(write=True) as db:
                append(db, str(number))

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(insert, range(30)))
        with self.db.session() as db:
            self.assertEqual(verify(db)["status"], "VALID")
            self.assertEqual(verify(db)["checked_entries"], 31)
