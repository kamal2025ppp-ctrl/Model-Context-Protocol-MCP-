"""Local FastAPI entry point for administrative services."""

import asyncio
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1.agents import router as agents_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.approvals import router as approvals_router
from app.api.v1.auth import router
from app.api.v1.chat import router as chat_router
from app.api.v1.discovery import router as discovery_router
from app.api.v1.forensics import router as forensics_router
from app.api.v1.maintenance import router as maintenance_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.observability import router as observability_router
from app.api.v1.policies import router as policies_router
from app.api.v1.readiness import router as readiness_router
from app.api.v1.risk import router as risk_router
from app.api.v1.roles import router as roles_router
from app.api.v1.servers import router as servers_router
from app.api.v1.threat_response import router as response_router
from app.api.v1.users import router as users_router
from app.authentication.errors import AuthError
from app.authentication.rate_limit import LoginLimiter
from app.authentication.service import AuthService
from app.config.codespaces import codespace_origin
from app.config.server_profiles import load_profiles
from app.database.initializer import initialize
from app.database.manager import Database
from app.discovery.monitor import monitor
from app.gateway.admission_limit import AdmissionLimit
from app.gateway.execution import recover_interrupted
from app.gateway.rate_guard import RateGuard
from app.gateway.sessions import SessionRegistry
from app.gateway.transport import router as mcp_router
from app.maintenance.vault import BackupVault
from app.mcp_adapter.stdio_pool import StdioPool
from app.middleware.body_limit import BodyLimitMiddleware
from app.policy_engine.opa import OpaEngine


def create_app(
    database_path: str | Path | None = None,
    origin: str | None = None,
    profile_path: str | Path | None = None,
    *,
    demo_mode: bool = False,
    codespace_demo: bool = False,
) -> FastAPI:
    path = database_path or os.environ.get("MCP_SENTINEL_DB_PATH", "data/sentinel.sqlite3")
    origin = origin or os.environ.get("MCP_SENTINEL_ORIGIN", "http://127.0.0.1:8000")
    parsed = urlsplit(origin)
    if codespace_demo and (not demo_mode or origin != codespace_origin()):
        raise ValueError("Codespaces is restricted to its exact demo origin")
    if (
        parsed.scheme not in {"http", "https"}
        or (not codespace_demo and parsed.hostname not in {"127.0.0.1", "localhost"})
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Only an exact loopback origin is supported")
    database = Database(path)
    profiles = load_profiles(profile_path or os.environ.get("MCP_SENTINEL_SERVER_PROFILES"))
    pool = StdioPool(profiles)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        initialize(database.path)
        recover_interrupted(database)
        if demo_mode:
            with database.session() as db:
                demo_servers = db.execute(
                    "SELECT id,profile_key FROM mcp_servers WHERE is_enabled=1"
                ).fetchall()
            for item in demo_servers:
                await pool.connect(item["id"], item["profile_key"])
        watcher = asyncio.create_task(monitor(database, pool))
        try:
            yield
        finally:
            watcher.cancel()
            with suppress(asyncio.CancelledError):
                await watcher
            await pool.close()

    app = FastAPI(title="MCP Sentinel", version="0.1.0", lifespan=lifespan)
    app.state.auth = AuthService(database)
    app.state.backup_vault = BackupVault(database.path)
    app.state.stdio_pool = pool
    app.state.mcp_sessions = SessionRegistry()
    app.state.admission_limit = AdmissionLimit()
    app.state.rate_guard = RateGuard()
    app.state.ollama_enabled = demo_mode and os.environ.get("MCP_SENTINEL_OLLAMA") == "1"
    app.state.ollama_lock = asyncio.Lock()
    app.state.direct_review = os.environ.get("MCP_SENTINEL_DIRECT_REVIEW") == "1"
    app.state.opa = OpaEngine()
    app.state.origin = origin
    app.state.codespace_demo = codespace_demo
    app.state.secure_cookies = parsed.scheme == "https"
    app.state.login_limiter = LoginLimiter()
    app.add_middleware(BodyLimitMiddleware)
    hosts = [parsed.hostname]
    if codespace_demo:
        # The GitHub proxy may preserve the external host or use the loopback host.
        hosts.extend(["127.0.0.1", "localhost"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    @app.exception_handler(AuthError)
    async def auth_error(_: Request, error: AuthError):
        headers = {"Cache-Control": "no-store"}
        if error.status == 429:
            headers["Retry-After"] = str(error.retry_after)
        return JSONResponse({"error": error.code}, status_code=error.status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, _error: RequestValidationError):
        return JSONResponse({"error": "INVALID_REQUEST"}, status_code=422)

    @app.middleware("http")
    async def no_cache(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["X-Frame-Options"] = "SAMEORIGIN"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "frame-ancestors 'self'; object-src 'none'; base-uri 'none'"
        )
        return response

    @app.get("/api/v1/health", tags=["Health"])
    def health():
        result = {"status": "online", "milestone": "backend_validation"}
        if demo_mode:
            result["demo_mode"] = True
        return result

    app.include_router(router, prefix="/api/v1")
    app.include_router(users_router, prefix="/api/v1")
    app.include_router(roles_router, prefix="/api/v1")
    app.include_router(agents_router, prefix="/api/v1")
    app.include_router(servers_router, prefix="/api/v1")
    app.include_router(discovery_router, prefix="/api/v1")
    app.include_router(forensics_router, prefix="/api/v1")
    app.include_router(policies_router, prefix="/api/v1")
    app.include_router(approvals_router, prefix="/api/v1")
    app.include_router(observability_router, prefix="/api/v1")
    app.include_router(analytics_router, prefix="/api/v1")
    app.include_router(maintenance_router, prefix="/api/v1")
    app.include_router(notifications_router, prefix="/api/v1")
    app.include_router(readiness_router, prefix="/api/v1")
    app.include_router(response_router, prefix="/api/v1")
    app.include_router(risk_router, prefix="/api/v1")
    if demo_mode:
        app.include_router(chat_router, prefix="/api/v1")
    app.include_router(mcp_router)
    dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    if (dist / "index.html").is_file():
        app.mount("/ui", StaticFiles(directory=dist, html=True), name="dashboard")

        @app.get("/", include_in_schema=False)
        def dashboard():
            return RedirectResponse("/ui/")

    return app


app = create_app()
