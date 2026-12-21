"""Keep dashboard delegation separate from bearer authentication on /mcp."""

from app.authentication.browser_context import csrf_cookie, session_cookie
from app.authentication.errors import AuthError
from app.authentication.origin import require_origin
from app.authorization.permissions import require_permission
from app.services.agents import get_agent, require_agent


def security_header(request, name, status, code):
    """Reject duplicate singleton security headers instead of choosing one value."""
    values = request.headers.getlist(name)
    if len(values) > 1:
        raise AuthError(status, code)
    return values[0] if values else None


def gateway_credential(request):
    if hasattr(request.state, "dashboard_agent"):
        return session_cookie(request)
    authorization = security_header(request, "authorization", 401, "AGENT_CREDENTIAL_INVALID")
    return (authorization or "").partition(" ")[2]


def gateway_agent(db, request):
    # Validate these even during initialization, and for the non-transport chat routes.
    security_header(request, "mcp-session-id", 400, "SESSION_INVALID")
    security_header(request, "mcp-protocol-version", 400, "PROTOCOL_VERSION_INVALID")
    agent_id = getattr(request.state, "dashboard_agent", None)
    if agent_id is None:
        return require_agent(
            db, security_header(request, "authorization", 401, "AGENT_CREDENTIAL_INVALID")
        )

    # The demo-only route sets this state internally. No client header can select it.
    require_origin(request)
    auth = request.app.state.auth
    actor = auth.require_session(db, gateway_credential(request))
    auth.require_csrf(
        actor, csrf_cookie(request), security_header(request, "x-csrf-token", 403, "CSRF_INVALID")
    )
    require_permission(db, actor, "agents.manage")
    agent = get_agent(db, agent_id)
    if agent["owner_id"] != actor["user_id"] or not agent["is_active"] or not agent["owner_active"]:
        raise AuthError(403, "CHAT_AGENT_UNAVAILABLE")
    request.state.dashboard_session_id = actor["session_id"]
    return agent
