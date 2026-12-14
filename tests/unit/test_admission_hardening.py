"""Regression checks for bounded admission and schema complexity."""

import json
from contextlib import ExitStack

import pytest

from app.authentication.errors import AuthError
from app.gateway.admission_limit import AdmissionLimit
from app.inspection.responses import check_output_schema
from app.validators.arguments import validate_arguments


def test_admission_limits_and_release():
    limiter = AdmissionLimit(maximum=3, per_agent=2)
    with ExitStack() as stack:
        stack.enter_context(limiter.reserve(1))
        stack.enter_context(limiter.reserve(1))
        with pytest.raises(AuthError, match="GATEWAY_BUSY"):
            with limiter.reserve(1):
                pytest.fail("Per-agent limit bypassed")
        stack.enter_context(limiter.reserve(2))
        with pytest.raises(AuthError, match="GATEWAY_BUSY"):
            with limiter.reserve(3):
                pytest.fail("Global limit bypassed")
    assert limiter.active == 0
    assert limiter.by_agent == {}
    with pytest.raises(RuntimeError, match="fixture"):
        with limiter.reserve(1):
            raise RuntimeError("fixture")
    assert limiter.active == 0


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "object", "properties": {"value": {"type": "number", "multipleOf": 0.1}}},
        {"type": "object", "unevaluatedProperties": False},
        {"type": "object", "properties": {"items": {"type": "array", "unevaluatedItems": False}}},
    ],
)
def test_expensive_schema_keywords_denied(schema):
    schema["properties"] = {
        **schema.get("properties", {}),
        "resource": {"type": "string"},
    }
    schema["required"] = ["resource"]
    document = {"name": "fixture", "inputSchema": schema}
    binding = json.dumps({"action": "read", "resource_argument": "resource"})
    with pytest.raises(AuthError, match="SCHEMA_COMPLEXITY_UNSUPPORTED"):
        validate_arguments(document, binding, {"resource": "F001"})
    with pytest.raises(AuthError, match="OUTPUT_SCHEMA_UNSUPPORTED"):
        check_output_schema(schema)
