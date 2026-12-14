"""Security administration: discovery, inspection and version-bound review."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.authentication.errors import AuthError
from app.authorization.permissions import authorized_session
from app.discovery import store
from app.discovery.catalog import read_catalog
from app.models.states import ToolStatus
from app.schemas.discovery import Approve, Review, ToolStatusChange
from app.services.servers import get_server

router = APIRouter(tags=["Tool discovery and review"])
Offset = Annotated[int, Query(ge=0, le=100000)]
Limit = Annotated[int, Query(ge=1, le=100)]
# Metadata is larger than ordinary list results.
DefinitionLimit = Annotated[int, Query(ge=1, le=20)]
DISCOVERY_TIMEOUT = 10


async def _discover_locked(request: Request, server_id: int, permission: str) -> dict:
    """Called with the pool lock held; never hold a DB write lock across network I/O."""
    pool = request.app.state.stdio_pool
    with authorized_session(request, permission, write=True) as (db, actor):
        server = get_server(db, server_id)
        actor_id = actor["user_id"]
        if not server["is_enabled"]:
            raise AuthError(409, "SERVER_DISABLED")
        if pool.state(server_id) != "CONNECTED":
            raise AuthError(409, "SERVER_NOT_CONNECTED")
        if server["profile_key"] not in pool.profiles:
            raise AuthError(409, "PROFILE_UNAVAILABLE")
    try:
        session = pool.connections[server_id].ready.result()
        items = await asyncio.wait_for(read_catalog(session), DISCOVERY_TIMEOUT)
        with authorized_session(request, permission, write=True) as (db, actor):
            current = get_server(db, server_id)
            if not current["is_enabled"] or current["profile_key"] != server["profile_key"]:
                raise AuthError(409, "SERVER_CHANGED")
            return store.synchronize(db, actor["user_id"], server_id, items)
    except BaseException as error:
        if isinstance(error, AuthError):
            reason = error.code
        elif isinstance(error, TimeoutError):
            reason = "DISCOVERY_TIMEOUT"
        elif isinstance(error, asyncio.CancelledError):
            reason = "DISCOVERY_CANCELLED"
        else:
            reason = "DISCOVERY_PROTOCOL_ERROR"
        # A partial or invalid catalog must never preserve stale approvals.
        try:
            with request.app.state.auth.database.session(write=True) as db:
                store.fail_discovery(db, actor_id, server_id, reason)
        finally:
            await pool.disconnect(server_id)
        if isinstance(error, (AuthError, asyncio.CancelledError)):
            raise
        if isinstance(error, TimeoutError):
            raise AuthError(504, reason) from error
        if isinstance(error, Exception):
            raise AuthError(502, reason) from error
        raise


@router.post("/servers/{server_id}/discover")
async def discover(server_id: int, request: Request) -> dict:
    async with request.app.state.stdio_pool.lock:
        return await _discover_locked(request, server_id, "tools.discover")


@router.get("/tools")
def tools(
    request: Request,
    offset: Offset = 0,
    limit: Limit = 25,
    server_id: Annotated[int | None, Query(gt=0)] = None,
    status: ToolStatus | None = None,
    search: Annotated[str | None, Query(max_length=128)] = None,
) -> dict:
    with authorized_session(request, "tools.read") as (db, _):
        return store.list_tools(db, offset, limit, server_id, status, search)


@router.get("/tools/{tool_id}")
def tool(tool_id: int, request: Request) -> dict:
    with authorized_session(request, "tools.read") as (db, _):
        return store.get_tool(db, tool_id)


@router.get("/tools/{tool_id}/definitions")
def definitions(
    tool_id: int, request: Request, offset: Offset = 0, limit: DefinitionLimit = 10
) -> dict:
    with authorized_session(request, "tools.read") as (db, _):
        return store.definitions(db, tool_id, offset, limit)


@router.get("/tools/{tool_id}/integrity")
def integrity(tool_id: int, request: Request) -> dict:
    with authorized_session(request, "tools.read") as (db, _):
        return store.integrity(db, tool_id)


@router.post("/tools/{tool_id}/inspect")
async def inspect(tool_id: int, request: Request) -> dict:
    async with request.app.state.stdio_pool.lock:
        with authorized_session(request, "tools.discover", write=True) as (db, _):
            server_id = store.get_tool(db, tool_id)["server_id"]
        await _discover_locked(request, server_id, "tools.discover")
        with authorized_session(request, "tools.discover") as (db, _):
            return store.integrity(db, tool_id)


@router.patch("/tools/{tool_id}/status")
async def set_status(tool_id: int, body: ToolStatusChange, request: Request) -> dict:
    async with request.app.state.stdio_pool.lock:
        with authorized_session(request, "tools.disable", write=True) as (db, actor):
            return store.set_status(db, actor["user_id"], tool_id, body.status)


@router.get("/definitions/{definition_id}")
def definition(definition_id: int, request: Request) -> dict:
    with authorized_session(request, "tools.read") as (db, _):
        return store.get_definition(db, definition_id)


@router.get("/definitions/{definition_id}/compare")
def compare(definition_id: int, request: Request, other_id: Annotated[int, Query(gt=0)]) -> dict:
    with authorized_session(request, "tools.read") as (db, _):
        return store.compare(db, definition_id, other_id)


@router.post("/definitions/{definition_id}/approve")
async def approve(definition_id: int, body: Approve, request: Request) -> dict:
    async with request.app.state.stdio_pool.lock:
        with authorized_session(request, "tools.review", write=True) as (db, _):
            definition = store.get_definition(db, definition_id)
            tool = store.get_tool(db, definition["tool_id"])
            if (
                definition["review_status"] != "PENDING"
                or definition["definition_hash"] != body.expected_hash
                or not definition["integrity_valid"]
                or tool["status"] == "DISABLED"
            ):
                raise AuthError(409, "DEFINITION_NOT_REVIEWABLE")
            server_id = tool["server_id"]
        # An approval requires a new, complete live snapshot; changed metadata is
        # committed before returning the stale-version rejection to the reviewer.
        await _discover_locked(request, server_id, "tools.review")
        with authorized_session(request, "tools.review", write=True) as (db, actor):
            return store.review(db, actor["user_id"], definition_id, body, True)


@router.post("/definitions/{definition_id}/reject")
async def reject(definition_id: int, body: Review, request: Request) -> dict:
    async with request.app.state.stdio_pool.lock:
        with authorized_session(request, "tools.review", write=True) as (db, actor):
            return store.review(db, actor["user_id"], definition_id, body, False)


@router.get("/discovery/history")
def history(request: Request, offset: Offset = 0, limit: Limit = 25) -> dict:
    with authorized_session(request, "tools.read") as (db, _):
        return store.history(db, offset, limit)
