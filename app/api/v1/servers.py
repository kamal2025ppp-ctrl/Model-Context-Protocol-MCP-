"""Administrative stdio server registry and connection lifecycle."""

from typing import Annotated

from fastapi import APIRouter, Query, Request

from app.audit.registry import record_registry
from app.authentication.errors import AuthError
from app.authentication.tokens import timestamp
from app.authorization.permissions import authorized_session
from app.schemas.registry import ServerCreate, ServerUpdate
from app.services import servers

router = APIRouter(prefix="/servers", tags=["MCP servers"])
READ = ("servers.manage", "servers.read")
OPERATE = ("servers.manage", "servers.operate")
Offset = Annotated[int, Query(ge=0, le=100000)]
Limit = Annotated[int, Query(ge=1, le=100)]


def _state(pool, item: dict) -> dict:
    return {
        **item,
        "profile_available": item["profile_key"] in pool.profiles,
        "connection_state": pool.state(item["id"]) if item["is_enabled"] else "DISABLED",
    }


@router.get("")
async def list_servers(request: Request, offset: Offset = 0, limit: Limit = 25) -> dict:
    pool = request.app.state.stdio_pool
    async with pool.lock:
        with authorized_session(request, READ) as (db, _):
            result = servers.list_servers(db, offset, limit)
            result["items"] = [_state(pool, item) for item in result["items"]]
            return result


@router.post("", status_code=201)
async def create(body: ServerCreate, request: Request) -> dict:
    pool = request.app.state.stdio_pool
    async with pool.lock:
        with authorized_session(request, "servers.manage", write=True) as (db, actor):
            item = servers.create_server(
                db, actor["user_id"], body.name, body.profile_key, pool.profiles
            )
            return _state(pool, item)


@router.get("/overview")
async def overview(request: Request) -> dict:
    pool = request.app.state.stdio_pool
    async with pool.lock:
        with authorized_session(request, READ) as (db, _):
            counts = dict.fromkeys(("CONNECTED", "CONNECTING", "DISCONNECTED", "DISABLED"), 0)
            for row in db.execute("SELECT id,is_enabled FROM mcp_servers"):
                state = pool.state(row["id"]) if row["is_enabled"] else "DISABLED"
                counts[state] += 1
            return {"total": sum(counts.values()), "states": counts, "as_of": timestamp()}


@router.get("/{server_id}")
@router.get("/{server_id}/status")
async def detail(server_id: int, request: Request) -> dict:
    pool = request.app.state.stdio_pool
    async with pool.lock:
        with authorized_session(request, READ) as (db, _):
            return _state(pool, servers.get_server(db, server_id))


@router.patch("/{server_id}")
async def update(server_id: int, body: ServerUpdate, request: Request) -> dict:
    pool = request.app.state.stdio_pool
    async with pool.lock:
        with authorized_session(request, "servers.manage", write=True) as (db, actor):
            item = servers.update_server(
                db, actor["user_id"], server_id, body.model_dump(exclude_unset=True)
            )
        if not item["is_enabled"]:
            await pool.disconnect(server_id)
        return _state(pool, item)


async def _operation(server_id: int, request: Request, operation: str) -> dict:
    pool = request.app.state.stdio_pool
    async with pool.lock:
        with authorized_session(request, OPERATE, write=True) as (db, actor):
            item = servers.get_server(db, server_id)
            actor_id = actor["user_id"]
            if operation != "DISCONNECT" and not item["is_enabled"]:
                raise AuthError(409, "SERVER_DISABLED")
            if operation != "DISCONNECT" and item["profile_key"] not in pool.profiles:
                raise AuthError(409, "PROFILE_UNAVAILABLE")
            record_registry(db, actor_id, "server", server_id, f"SERVER_{operation}", "STARTED")
        try:
            if operation == "CONNECT":
                await pool.connect(server_id, item["profile_key"])
            elif operation == "DISCONNECT":
                await pool.disconnect(server_id)
            else:
                await pool.ping(server_id)
            with authorized_session(request, OPERATE, write=True) as (db, actor):
                if operation != "DISCONNECT":
                    db.execute(
                        "UPDATE mcp_servers SET last_seen_at=? WHERE id=?",
                        (timestamp(), server_id),
                    )
                record_registry(db, actor["user_id"], "server", server_id, f"SERVER_{operation}")
                return _state(pool, servers.get_server(db, server_id))
        except BaseException:
            # Failed operation or revoked permission must not leave an open connection.
            await pool.disconnect(server_id)
            with request.app.state.auth.database.session(write=True) as db:
                record_registry(db, actor_id, "server", server_id, f"SERVER_{operation}", "FAILED")
            raise


@router.post("/{server_id}/connect")
async def connect(server_id: int, request: Request) -> dict:
    return await _operation(server_id, request, "CONNECT")


@router.post("/{server_id}/disconnect")
async def disconnect(server_id: int, request: Request) -> dict:
    return await _operation(server_id, request, "DISCONNECT")


@router.post("/{server_id}/test")
async def test_connection(server_id: int, request: Request) -> dict:
    return await _operation(server_id, request, "TEST")
