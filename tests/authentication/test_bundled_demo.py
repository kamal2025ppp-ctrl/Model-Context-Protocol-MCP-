"""The demo setup discovers real tools without granting execution permissions."""

import asyncio
import json
import shutil
from pathlib import Path

from app.authentication.bootstrap import bootstrap_admin
from app.authentication.passwords import hash_password
from app.database.initializer import initialize
from app.database.manager import Database
from app.demo_independent import EXPECTED_TOOLS, setup_independent
from app.services import users


def test_bundled_demo_setup(tmp_path):
    root = Path(__file__).resolve().parents[2] / "mcp_servers" / "independent"
    local = tmp_path / "independent"
    shutil.copytree(root, local, ignore=shutil.ignore_patterns("data", "__pycache__", "*.pyc"))
    demo = tmp_path / "demo"
    demo.mkdir()
    path = demo / "sentinel-demo.sqlite3"
    initialize(path)
    database = Database(path)
    password = "local-test-password-123"
    admin = bootstrap_admin(database, "demo-admin", "Demo admin", password)
    with database.session(write=True) as db:
        users.create_user(
            db, admin, "demo-security", "Security", hash_password(password), "SECURITY_ADMIN"
        )
    (demo / ".sentinel-demo.json").write_text('{"format":"sentinel-demo-v1"}', encoding="utf-8")
    profiles = demo / "profiles.json"
    profiles.write_text("{}", encoding="utf-8")
    asyncio.run(setup_independent(path, profiles, local))
    asyncio.run(setup_independent(path, profiles, local))
    assert "independent_tools" in json.loads(profiles.read_text(encoding="utf-8"))
    with database.session() as db:
        assert db.execute("SELECT count(*) FROM mcp_servers").fetchone()[0] == 1
        rows = db.execute("SELECT name,status FROM tools").fetchall()
        assert {row["name"] for row in rows} == EXPECTED_TOOLS
        assert {row["status"] for row in rows} == {"PENDING"}
        assert db.execute("SELECT count(*) FROM security_policies").fetchone()[0] == 0


def test_clean_demo_has_no_synthetic_calls(tmp_path):
    from app.demo import prepare
    from app.policy_engine.opa import OpaEngine

    if OpaEngine().executable is None:
        import pytest

        pytest.skip("OPA is required for demo preparation")
    path, _, _, _ = asyncio.run(prepare(tmp_path / "clean", "local-test-password-123", clean=True))
    with Database(path).session() as db:
        for table in ("tool_calls", "approval_requests"):
            assert db.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == 0
        assert (
            db.execute(
                "SELECT count(*) FROM audit_logs WHERE event_code='DEMO_FIXTURE'"
            ).fetchone()[0]
            == 0
        )


def test_private_account_bootstrap(tmp_path):
    import pytest

    from ai_agent.dlp import DLPError, dlp_guard
    from app.authentication.passwords import verify_password
    from app.demo import prepare, private_credentials
    from app.policy_engine.opa import OpaEngine

    passwords = private_credentials()
    assert len(set(passwords.values())) == 5
    for password in passwords.values():
        with pytest.raises(DLPError):
            dlp_guard("hello " + password)
    if OpaEngine().executable is None:
        pytest.skip("OPA is required for demo preparation")
    path, _, _, _ = asyncio.run(
        prepare(tmp_path / "private", passwords["demo-admin"], clean=True, passwords=passwords)
    )
    with Database(path).session() as db:
        accounts = db.execute("SELECT username,password_hash FROM users").fetchall()
        assert len(accounts) == 5
        for name, encoded in accounts:
            assert verify_password(passwords[name], encoded)
        assert db.execute("SELECT count(*) FROM tool_calls").fetchone()[0] == 0
