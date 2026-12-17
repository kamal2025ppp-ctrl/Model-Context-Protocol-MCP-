"""One-time discovery of bundled synthetic tools in the explicit Codespaces demo."""

import sys
from pathlib import Path

from app.config.independent_profile import PROFILE_KEY, add_profile
from app.config.server_profiles import load_profiles
from app.database.manager import Database
from app.discovery import store as discovery
from app.discovery.catalog import read_catalog
from app.mcp_adapter.stdio_pool import StdioPool
from app.services import servers

EXPECTED_TOOLS = {
    "read_record",
    "search_records",
    "create_record",
    "update_record",
    "delete_record",
    "get_statistics",
    "generate_report",
}


async def setup_independent(path: Path, profiles: Path, tool_root: Path):
    database = Database(path)
    with database.session() as db:
        actors = dict(
            db.execute(
                """SELECT u.username,u.id FROM users u JOIN roles r ON r.id=u.role_id
                WHERE u.is_active=1 AND (
                    (u.username='demo-admin' AND r.code='SYSTEM_ADMIN') OR
                    (u.username='demo-security' AND r.code='SECURITY_ADMIN')
                )"""
            ).fetchall()
        )
        if set(actors) != {"demo-admin", "demo-security"}:
            print("Independent server setup skipped: required demo roles unavailable.", flush=True)
            return
        existing = db.execute(
            "SELECT id,is_enabled FROM mcp_servers WHERE profile_key=?", (PROFILE_KEY,)
        ).fetchone()
        if existing is not None:
            if not existing["is_enabled"]:
                return
            if db.execute(
                "SELECT 1 FROM tools WHERE server_id=? LIMIT 1", (existing["id"],)
            ).fetchone():
                return

    catalog_path = add_profile(path.parent, tool_root, Path(sys.executable))
    if catalog_path.resolve() != profiles.resolve():
        raise ValueError("Unexpected demo profile catalog")
    catalog = load_profiles(catalog_path)
    pool = StdioPool(catalog)
    try:
        await pool.connect(0, PROFILE_KEY)
        items = await read_catalog(pool.connections[0].ready.result())
        if {item.name for item in items} != EXPECTED_TOOLS:
            raise RuntimeError("Unexpected independent tool catalog")
    finally:
        await pool.close()

    with database.session(write=True) as db:
        if existing is None:
            server = servers.create_server(
                db, actors["demo-admin"], "Independent Tool Server", PROFILE_KEY, catalog
            )
            server_id = server["id"]
        else:
            server_id = existing["id"]
        discovery.synchronize(db, actors["demo-security"], server_id, items)
    print("Independent Tool Server: seven tools discovered; review required.", flush=True)
