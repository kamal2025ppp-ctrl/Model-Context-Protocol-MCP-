"""Administrative authentication API; same-origin browser sessions only."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response

from app.authentication.errors import AuthError
from app.authentication.passwords import validate_password
from app.authentication.service import AuthService
from app.schemas.auth import LoginRequest, PasswordChangeRequest

router = APIRouter(prefix="/auth", tags=["Authentication"])
SESSION_COOKIE = "sentinel_session"
CSRF_COOKIE = "sentinel_csrf"


def _origin(request: Request) -> None:
    if request.headers.get("origin") != request.app.state.origin:
        raise AuthError(403, "ORIGIN_INVALID")


def _service(request: Request) -> AuthService:
    return request.app.state.auth


def _credentials(request: Request) -> tuple[str | None, str | None, str | None]:
    return (
        request.cookies.get(SESSION_COOKIE),
        request.cookies.get(CSRF_COOKIE),
        request.headers.get("x-csrf-token"),
    )


def _clear(request: Request, response: Response) -> None:
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(
            name,
            path="/",
            secure=request.app.state.secure_cookies,
            httponly=name == SESSION_COOKIE,
            samesite="strict",
        )


@router.post("/login")
def login(body: LoginRequest, request: Request, response: Response) -> dict:
    _origin(request)
    address = request.client.host if request.client else "unknown"
    request.app.state.login_limiter.check(address)
    user, session, csrf, ttl = _service(request).login(body.username, body.password)
    for name, value in ((SESSION_COOKIE, session), (CSRF_COOKIE, csrf)):
        response.set_cookie(
            name,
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
    return _service(request).me(request.cookies.get(SESSION_COOKIE))


@router.post("/logout")
def logout(request: Request, response: Response) -> dict:
    _origin(request)
    _service(request).logout(*_credentials(request))
    _clear(request, response)
    return {"status": "ok"}


@router.post("/change-password")
def change_password(body: PasswordChangeRequest, request: Request, response: Response) -> dict:
    _origin(request)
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
    return _service(request).sessions(request.cookies.get(SESSION_COOKIE), offset, limit)


@router.delete("/sessions/{session_id}")
def revoke(session_id: int, request: Request, response: Response) -> dict:
    _origin(request)
    current = _service(request).revoke(*_credentials(request), session_id=session_id)
    if current:
        _clear(request, response)
    return {"status": "ok"}
