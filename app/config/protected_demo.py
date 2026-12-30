"""Startup checks for the isolated, local, protected lab."""

import sys
from pathlib import Path

from app.audit.integrity import verify
from app.authentication.tokens import timestamp
from app.config.server_profiles import load_profiles
from app.database.manager import Database
from app.services.agents import invalidate


def check_profiles(catalog: Path, root: Path):
    """Check expected launchers and the copied lab code before resuming a local demo."""
    directory = catalog.parent / "independent"
    main = root / "mcp_servers" / "demo_server.py"
    expected = {
        "demo_lab": main,
        "demo_archive": main,
        "independent_tools": directory / "server.py",
    }
    profiles = load_profiles(catalog)
    if profiles.keys() != expected.keys():
        raise ValueError("Unexpected protected profile catalog")
    for name, entry in profiles.items():
        if entry.executable != Path(sys.executable) or entry.script != expected[name]:
            raise ValueError("Unexpected protected launcher")
    source = root / "mcp_servers" / "independent"
    for relative in (
        "server.py",
        "tool_server/__init__.py",
        "tool_server/server.py",
        "tool_server/schemas.py",
        "tool_server/store.py",
    ):
        target = directory / relative
        original = source / relative
        if (
            target.resolve(strict=True) != target
            or target.stat().st_size != original.stat().st_size
            or target.read_bytes() != original.read_bytes()
        ):
            raise ValueError("Protected tool sources changed. Review the installation.")


def restart_private_lab(path: Path):
    """Keep user-managed roles. No session, approval or bearer survives restart."""
    with Database(path).session(write=True) as db:
        if verify(db)["status"] != "VALID":
            raise RuntimeError("Audit verification failed. Protected startup stopped.")
        now = timestamp()
        db.execute("UPDATE admin_sessions SET revoked_at=? WHERE revoked_at IS NULL", (now,))
        for row in db.execute("SELECT id FROM agents").fetchall():
            invalidate(db, row["id"])
        db.execute(
            """INSERT INTO audit_logs(event_code,outcome,details_json,created_at)
            VALUES ('PROTECTED_RESTART','SUCCESS','{}',?)""",
            (now,),
        )
