"""Keep dashboard delegation separate from bearer authentication on /mcp."""

from app.authentication.browser_context import csrf_cookie, session_cookie
from app.authentication.errors import AuthError
from app.authentication.origin import require_origin
from app.authorization.permissions import require_permission
from app.services.agents import get_agent, require_agent


def gateway_credential(request):
    if hasattr(request.state, "dashboard_agent"):
        return session_cookie(request)
    return (request.headers.get("authorization") or "").partition(" ")[2]


def gateway_agent(db, request):
    agent_id = getattr(request.state, "dashboard_agent", None)
    if agent_id is None:
        return require_agent(db, request.headers.get("authorization"))

    # The demo-only route sets this state internally. No client header can select it.
    require_origin(request)
    auth = request.app.state.auth
    actor = auth.require_session(db, gateway_credential(request))
    auth.require_csrf(actor, csrf_cookie(request), request.headers.get("x-csrf-token"))
    require_permission(db, actor, "agents.manage")
    agent = get_agent(db, agent_id)
    if agent["owner_id"] != actor["user_id"] or not agent["is_active"] or not agent["owner_active"]:
        raise AuthError(403, "CHAT_AGENT_UNAVAILABLE")
    request.state.dashboard_session_id = actor["session_id"]
    return agent
