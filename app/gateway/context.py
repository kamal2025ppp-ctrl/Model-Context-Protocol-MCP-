"""Check that an admitted tool still has the same approved execution context."""

from app.authentication.errors import AuthError


def current_tool(db, name):
    return db.execute(
        """SELECT t.id AS tool_id,t.name,t.status,t.server_id,s.is_enabled,s.profile_key,
        d.id AS definition_id,d.definition_hash,d.definition_json,d.resource_binding_json
        FROM tools t JOIN mcp_servers s ON s.id=t.server_id
        LEFT JOIN tool_definitions d ON d.tool_id=t.id AND d.review_status='APPROVED'
        WHERE t.public_name=?""",
        (name,),
    ).fetchone()


def require_unchanged(db, name, previous):
    current = current_tool(db, name)
    if current is None or dict(current) != dict(previous):
        raise AuthError(403, "DEFINITION_CHANGED")
    if current["status"] != "ACTIVE" or not current["is_enabled"]:
        raise AuthError(403, "TOOL_NOT_AVAILABLE")
    return current
