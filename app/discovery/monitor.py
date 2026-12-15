"""Opportunistic idle-time catalog checks; call-time checks remain mandatory."""

import asyncio
import logging

from app.discovery import store
from app.discovery.catalog import read_catalog

INTERVAL = 30
logger = logging.getLogger(__name__)


async def poll_once(database, pool):
    for server_id in list(pool.connections):
        if pool.lock.locked():
            return
        async with pool.lock:
            if pool.state(server_id) != "CONNECTED":
                continue
            with database.session() as db:
                server = db.execute(
                    "SELECT is_enabled FROM mcp_servers WHERE id=?", (server_id,)
                ).fetchone()
            if not server or not server["is_enabled"]:
                await pool.disconnect(server_id)
                continue
            try:
                session = pool.connections[server_id].ready.result()
                items = await asyncio.wait_for(read_catalog(session), 10)
                with database.session(write=True) as db:
                    store.synchronize(db, None, server_id, items)
            except Exception:
                try:
                    with database.session(write=True) as db:
                        store.fail_discovery(db, None, server_id, "DISCOVERY_FAILED")
                finally:
                    await pool.disconnect(server_id)


async def monitor(database, pool):
    while True:
        await asyncio.sleep(INTERVAL)
        try:
            await poll_once(database, pool)
        except Exception:
            logger.warning("Catalog monitor cycle failed")
