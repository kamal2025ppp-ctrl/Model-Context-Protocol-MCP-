"""Bounded argument validation and session registry tests."""

import pytest

from app.authentication.errors import AuthError
from app.authentication.tokens import new_token
from app.gateway.sessions import SessionRegistry
from app.validators.arguments import validate_arguments

BINDING = '{"action":"read","resource_argument":"record_id"}'


def document(extra=None):
    schema = {
        "type": "object",
        "properties": {"record_id": {"type": "integer"}},
        "required": ["record_id"],
    }
    schema.update(extra or {})
    return {"name": "read_record", "inputSchema": schema}


def test_resource_binding_and_validation():
    assert validate_arguments(document(), BINDING, {"record_id": 1}) == ("read", "1")
    with pytest.raises(AuthError, match="INVALID_SCHEMA"):
        validate_arguments(document(), BINDING, {"record_id": "1"})
    with pytest.raises(AuthError, match="INVALID_SCHEMA"):
        validate_arguments(document(), BINDING, {})
    with pytest.raises(AuthError, match="INVALID_SCHEMA"):
        validate_arguments(document(), BINDING, {"record_id": 1, "extra": True})
    with pytest.raises(AuthError, match="RESOURCE_BINDING_INVALID"):
        validate_arguments(document(), None, {"record_id": 1})


def test_expensive_schema_denied():
    schema = document({"allOf": [{"type": "object"}]})
    with pytest.raises(AuthError, match="SCHEMA_COMPLEXITY_UNSUPPORTED"):
        validate_arguments(schema, BINDING, {"record_id": 1})


def test_session_expiration_and_close():
    registry = SessionRegistry()
    token = new_token()
    sid = registry.create(1, token)
    session = registry.require(sid, 1, token)
    session.deadline = 0
    with pytest.raises(AuthError, match="SESSION_INVALID"):
        registry.require(sid, 1, token)
    sid = registry.create(1, token)
    registry.close(sid)
    with pytest.raises(AuthError, match="SESSION_INVALID"):
        registry.require(sid, 1, token)
