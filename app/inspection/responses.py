"""Conservative response release checks for trusted local text/JSON tools."""

import re

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from ai_agent.dlp import DLPError, inspect_value
from app.authentication.errors import AuthError
from app.discovery.definitions import canonical_json, indicators, walk
from app.validators.arguments import UNSUPPORTED

SECRET_KEY = re.compile(
    r"^(?:password|passwd|secret|client[_-]?secret|api[_-]?key|"
    r"access[_-]?token|refresh[_-]?token|token|authorization|private[_-]?key)$",
    re.I,
)
SECRET_TEXT = re.compile(
    r"(?i)(?:-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"\bbearer\s+[A-Za-z0-9_.-]{16,}|"
    r"\b(?:password|api[_-]?key|access[_-]?token|secret)\s*[=:]\s*\S+)"
)


def check_output_schema(schema):
    if schema is None:
        return
    for node in walk(schema):
        if isinstance(node, dict) and UNSUPPORTED.intersection(node):
            raise AuthError(422, "OUTPUT_SCHEMA_UNSUPPORTED")


def _scan(value, credential, depth=0):
    if depth > 16:
        raise AuthError(422, "RESPONSE_DEPTH_EXCEEDED")
    if isinstance(value, dict):
        for key, child in value.items():
            if SECRET_KEY.fullmatch(key) and child is not None and child != "":
                raise AuthError(422, "RESPONSE_SENSITIVE_DATA")
            _scan(key, credential, depth + 1)
            _scan(child, credential, depth + 1)
    elif isinstance(value, list):
        for child in value:
            _scan(child, credential, depth + 1)
    elif isinstance(value, str):
        if (credential and credential in value) or SECRET_TEXT.search(value):
            raise AuthError(422, "RESPONSE_SENSITIVE_DATA")


def inspect_response(raw, schema, max_bytes, credential):
    """Return a fresh allowlisted result, never forward upstream metadata."""
    try:
        if not isinstance(raw, dict):
            raise AuthError(422, "RESPONSE_INVALID")
        _scan(raw, credential)
        encoded = canonical_json(raw)
        if len(encoded.encode("utf-8")) > max_bytes:
            raise AuthError(422, "RESPONSE_TOO_LARGE")
        if indicators(raw):
            raise AuthError(422, "RESPONSE_SUSPICIOUS_CONTENT")
        content = raw.get("content")
        if not isinstance(content, list) or len(content) > 64:
            raise AuthError(422, "RESPONSE_CONTENT_INVALID")
        clean = []
        for entry in content:
            if (
                not isinstance(entry, dict)
                or entry.get("type") != "text"
                or not isinstance(entry.get("text"), str)
            ):
                raise AuthError(422, "RESPONSE_CONTENT_UNSUPPORTED")
            clean.append({"type": "text", "text": entry["text"]})
        structured = raw.get("structuredContent")
        if structured is not None and not isinstance(structured, dict):
            raise AuthError(422, "RESPONSE_CONTENT_INVALID")
        if schema is not None:
            check_output_schema(schema)
            if structured is None:
                raise AuthError(422, "RESPONSE_SCHEMA_INVALID")
            Draft202012Validator(schema).validate(structured)
        result = {"isError": False, "content": clean}
        if structured is not None:
            result["structuredContent"] = structured
            # Avoid contradictory unstructured content beside validated JSON.
            result["content"] = [{"type": "text", "text": canonical_json(structured)}]
        if len(canonical_json(result).encode("utf-8")) > max_bytes:
            raise AuthError(422, "RESPONSE_TOO_LARGE")
        try:
            inspect_value(result, output=True)
        except DLPError as error:
            if error.reason == "UNTRUSTED_INSTRUCTION":
                raise AuthError(422, "RESPONSE_SUSPICIOUS_CONTENT") from None
            raise AuthError(422, "RESPONSE_SENSITIVE_DATA") from None
        return result
    except ValidationError as error:
        raise AuthError(422, "RESPONSE_SCHEMA_INVALID") from error
    except (ValueError, TypeError, RecursionError, AttributeError, OverflowError) as error:
        raise AuthError(422, "RESPONSE_INVALID") from error
