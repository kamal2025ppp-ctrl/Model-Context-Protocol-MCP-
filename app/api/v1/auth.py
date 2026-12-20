"""Administrative authentication API; same-origin browser sessions only."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response

from app.authentication.browser_context import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    browser_context,
    cookie_name,
    csrf_cookie,
    session_cookie,
)
from app.authentication.errors import AuthError
from app.authentication.origin import require_origin
from app.authentication.passwords import validate_password
from app.authentication.service import AuthService
from app.schemas.auth import LoginRequest, PasswordChangeRequest

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _service(request: Request) -> AuthService:
    return request.app.state.auth


def _credentials(request: Request) -> tuple[str | None, str | None, str | None]:
    return (
        session_cookie(request),
        csrf_cookie(request),
        request.headers.get("x-csrf-token"),
    )


def _clear(request: Request, response: Response) -> None:
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(
            cookie_name(request, name),
            path="/",
            secure=request.app.state.secure_cookies,
            httponly=name == SESSION_COOKIE,
            samesite="strict",
        )


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response) -> dict:
    require_origin(request)
    address = request.client.host if request.client else "unknown"
    context = browser_context(request)
    request.app.state.login_limiter.check(address, body.username)
    user, session, csrf, ttl = _service(request).login(
        body.username,
        body.password,
        previous_token=session_cookie(request) if context is not None else None,
    )
    for name, value in ((SESSION_COOKIE, session), (CSRF_COOKIE, csrf)):
        response.set_cookie(
            cookie_name(request, name),
            value,
            max_age=ttl,
            path="/",
            secure=request.app.state.secure_cookies,
            httponly=name == SESSION_COOKIE,
            samesite="strict",
        )
    return {"user": user}


@router.get("/me")
def me(request: Request) -> dict:
    return _service(request).me(session_cookie(request))


@router.post("/logout")
def logout(request: Request, response: Response) -> dict:
    require_origin(request)
    _service(request).logout(*_credentials(request))
    _clear(request, response)
    return {"status": "ok"}


@router.post("/change-password")
def change_password(body: PasswordChangeRequest, request: Request, response: Response) -> dict:
    require_origin(request)
    try:
        validate_password(body.new_password)
    except ValueError as error:
        raise AuthError(422, "PASSWORD_INVALID") from error
    _service(request).change_password(
        *_credentials(request),
        current_password=body.current_password,
        new_password=body.new_password,
    )
    _clear(request, response)
    return {"status": "ok"}


@router.get("/sessions")
def sessions(
    request: Request,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> dict:
    return _service(request).sessions(session_cookie(request), offset, limit)


@router.delete("/sessions/{session_id}")
def revoke(session_id: int, request: Request, response: Response) -> dict:
    require_origin(request)
    current = _service(request).revoke(*_credentials(request), session_id=session_id)
    if current:
        _clear(request, response)
    return {"status": "ok"}
