"""Local FastAPI entry point for administrative services."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.v1.auth import router
from app.api.v1.roles import router as roles_router
from app.api.v1.users import router as users_router
from app.authentication.errors import AuthError
from app.authentication.rate_limit import LoginLimiter
from app.authentication.service import AuthService
from app.database.initializer import initialize
from app.database.manager import Database
from app.middleware.body_limit import BodyLimitMiddleware


def create_app(
    database_path: str | Path | None = None,
    origin: str | None = None,
) -> FastAPI:
    path = database_path or os.environ.get("MCP_SENTINEL_DB_PATH", "data/sentinel.sqlite3")
    origin = origin or os.environ.get("MCP_SENTINEL_ORIGIN", "http://127.0.0.1:8000")
    parsed = urlsplit(origin)
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.hostname not in {"127.0.0.1", "localhost"}
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path
        or parsed.query
        or parsed.fragment
    ):
        raise ValueError("Only an exact loopback origin is supported")
    database = Database(path)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        initialize(database.path)
        yield

    app = FastAPI(title="MCP Sentinel", version="0.1.0", lifespan=lifespan)
    app.state.auth = AuthService(database)
    app.state.origin = origin
    app.state.secure_cookies = parsed.scheme == "https"
    app.state.login_limiter = LoginLimiter()
    app.add_middleware(BodyLimitMiddleware)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[parsed.hostname])

    @app.exception_handler(AuthError)
    async def auth_error(_: Request, error: AuthError):
        headers = {"Cache-Control": "no-store"}
        if error.status == 429:
            headers["Retry-After"] = "60"
        return JSONResponse({"error": error.code}, status_code=error.status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, _error: RequestValidationError):
        return JSONResponse({"error": "INVALID_REQUEST"}, status_code=422)

    @app.middleware("http")
    async def no_cache(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.get("/api/v1/health", tags=["Health"])
    def health():
        return {"status": "online", "milestone": "users_rbac"}

    app.include_router(router, prefix="/api/v1")
    app.include_router(users_router, prefix="/api/v1")
    app.include_router(roles_router, prefix="/api/v1")
    return app


app = create_app()
