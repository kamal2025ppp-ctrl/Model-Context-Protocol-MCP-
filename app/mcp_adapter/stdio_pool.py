"""Bounded local MCP subprocess lifecycle using the official SDK."""

import asyncio
import os
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass

from mcp import ClientSession, StdioServerParameters

from app.authentication.errors import AuthError
from app.config.server_profiles import ServerProfile
from app.mcp_adapter.bounded_stdio import bounded_stdio

PROTOCOL = "2025-11-25"
TIMEOUT = 10
MAX_CONNECTED = 4


@asynccontextmanager
async def open_stdio(profile: ServerProfile):
    # The profile is operator trusted, not a sandbox for hostile executable code.
    params = StdioServerParameters(
        command=str(profile.executable),
        args=["-I", str(profile.script)],
        cwd=str(profile.script.parent),
    )
    with open(os.devnull, "w", encoding="utf-8") as stderr:
        async with bounded_stdio(params, errlog=stderr) as (reader, writer):
            async with ClientSession(reader, writer) as session:
                yield session


@dataclass
class Connection:
    task: asyncio.Task
    ready: asyncio.Future
    stop: asyncio.Event


class StdioPool:
    def __init__(self, profiles: dict[str, ServerProfile], opener=open_stdio):
        self.profiles = dict(profiles)
        self.opener = opener
        self.connections: dict[int, Connection] = {}
        self.lock = asyncio.Lock()

    def state(self, server_id: int) -> str:
        item = self.connections.get(server_id)
        if item is None or item.task.done():
            return "DISCONNECTED"
        if item.ready.done() and not item.ready.cancelled():
            if item.ready.exception() is None:
                return "CONNECTED"
            return "DISCONNECTED"
        return "CONNECTING"

    async def _worker(self, profile: ServerProfile, ready, stop):
        try:
            async with self.opener(profile) as session:
                result = await session.initialize()
                if result.protocolVersion != PROTOCOL or result.capabilities.tools is None:
                    raise RuntimeError("Unsupported tool server")
                ready.set_result(session)
                await stop.wait()
        except asyncio.CancelledError:
            if not ready.done():
                ready.cancel()
            raise
        except Exception:
            if not ready.done():
                ready.set_exception(AuthError(502, "SERVER_CONNECTION_FAILED"))

    async def connect(self, server_id: int, key: str) -> None:
        if self.state(server_id) == "CONNECTED":
            return
        await self.disconnect(server_id)
        profile = self.profiles.get(key)
        if profile is None:
            raise AuthError(409, "PROFILE_UNAVAILABLE")
        running = sum(not item.task.done() for item in self.connections.values())
        if running >= MAX_CONNECTED:
            raise AuthError(409, "SERVER_CONNECTION_LIMIT")
        ready = asyncio.get_running_loop().create_future()
        stop = asyncio.Event()
        task = asyncio.create_task(self._worker(profile, ready, stop))
        self.connections[server_id] = Connection(task, ready, stop)
        try:
            await asyncio.wait_for(asyncio.shield(ready), TIMEOUT)
        except TimeoutError as error:
            await self.disconnect(server_id)
            raise AuthError(504, "SERVER_CONNECTION_TIMEOUT") from error
        except BaseException:
            await self.disconnect(server_id)
            raise

    async def disconnect(self, server_id: int) -> None:
        item = self.connections.pop(server_id, None)
        if item is None:
            return
        item.stop.set()
        if not item.ready.done():
            item.task.cancel()
        try:
            await asyncio.wait_for(asyncio.shield(item.task), TIMEOUT)
        except TimeoutError:
            item.task.cancel()
            with suppress(asyncio.CancelledError):
                await item.task
        except asyncio.CancelledError:
            if not item.task.done():
                item.task.cancel()
                raise
        finally:
            if item.ready.done() and not item.ready.cancelled():
                item.ready.exception()

    async def ping(self, server_id: int) -> None:
        if self.state(server_id) != "CONNECTED":
            raise AuthError(409, "SERVER_NOT_CONNECTED")
        session = self.connections[server_id].ready.result()
        try:
            await asyncio.wait_for(session.send_ping(), TIMEOUT)
        except Exception as error:
            await self.disconnect(server_id)
            raise AuthError(502, "SERVER_PING_FAILED") from error

    async def close(self) -> None:
        async with self.lock:
            for server_id in list(self.connections):
                await self.disconnect(server_id)
