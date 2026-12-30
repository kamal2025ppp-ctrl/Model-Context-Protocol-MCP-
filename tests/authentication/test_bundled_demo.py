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


def test_private_restart_checks_profiles_and_revokes_access(auth_path, auth_db, tmp_path):
    import sys

    import pytest

    from app.config.protected_demo import check_profiles, restart_private_lab
    from app.services import agents

    root = Path(__file__).resolve().parents[2]
    local = tmp_path / "independent"
    shutil.copytree(root / "mcp_servers" / "independent", local)
    profile = tmp_path / "profiles.json"
    main = root / "mcp_servers" / "demo_server.py"
    names = {"demo_lab": main, "demo_archive": main, "independent_tools": local / "server.py"}
    catalog = {k: {"executable": sys.executable, "script": str(v)} for k, v in names.items()}
    profile.write_text(json.dumps(catalog), encoding="utf-8")
    check_profiles(profile, root)
    (local / "tool_server" / "store.py").write_text("# changed", encoding="utf-8")
    with pytest.raises(ValueError, match="sources changed"):
        check_profiles(profile, root)
    owner = auth_db.execute("SELECT id FROM users WHERE username='admin'").fetchone()[0]
    agent = agents.create_agent(auth_db, owner, "Restart test", owner)["id"]
    agents.issue(auth_db, owner, agent)
    assert agents.get_agent(auth_db, agent)["credential_valid"]
    restart_private_lab(auth_path)
    assert not agents.get_agent(auth_db, agent)["credential_valid"]


def test_protected_launch_and_resume(tmp_path, monkeypatch):
    import io
    import sys

    import pytest
    from fastapi.testclient import TestClient

    from app import demo
    from app.policy_engine.opa import OpaEngine

    if OpaEngine().executable is None:
        pytest.skip("OPA is required for local startup")

    class Terminal(io.StringIO):
        def isatty(self):
            return True

    root = tmp_path / "local"
    shutil.copytree(demo.ROOT / "mcp_servers", root / "mcp_servers")
    dist = root / "frontend" / "dist"
    dist.mkdir(parents=True)
    (dist / "index.html").write_text("test", encoding="utf-8")
    directory = root / "private"
    passwords = demo.private_credentials()
    monkeypatch.setattr(demo, "ROOT", root)
    monkeypatch.setattr(demo, "private_credentials", lambda: passwords)
    monkeypatch.setattr(sys, "stdout", Terminal())
    monkeypatch.setenv("MCP_SENTINEL_AUTO_CONTAIN", "0")
    monkeypatch.setenv("MCP_SENTINEL_DIRECT_REVIEW", "0")
    argv = ["demo", "--directory", str(directory), "--protected"]
    monkeypatch.setattr(sys, "argv", argv)
    origin = "http://127.0.0.1:8000"
    calls = []

    def serve(app, **options):
        assert options["host"] == "127.0.0.1"
        with TestClient(app, base_url=origin) as client:
            response = client.post(
                "/api/v1/auth/login",
                headers={"Origin": origin},
                json={"username": "demo-admin", "password": passwords["demo-admin"]},
            )
            assert response.status_code == 200
            status = client.get("/api/v1/threat-response").json()
            assert status["direct_review"] and status["enabled"]
            assert len(client.get("/api/v1/chat/agents").json()["items"]) == 3
            calls.append(True)

    monkeypatch.setattr(demo.uvicorn, "run", serve)
    demo.main()
    monkeypatch.setattr(sys, "argv", [*argv, "--resume"])
    demo.main()
    assert len(calls) == 2
    monkeypatch.setattr(sys, "argv", [*argv[:-1], "--resume"])
    with pytest.raises(SystemExit):
        demo.main()
