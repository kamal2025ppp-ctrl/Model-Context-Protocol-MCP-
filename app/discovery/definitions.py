"""Bounded metadata inspection and deterministic fingerprints."""

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from app.authentication.errors import AuthError

NAME = re.compile(r"[A-Za-z0-9_.-]{1,128}")
DIALECTS = {
    "https://json-schema.org/draft/2020-12/schema",
    "https://json-schema.org/draft/2020-12/schema#",
}
MAX_DEFINITION_BYTES = 32768
MAX_DEPTH = 16


def canonical_json(value) -> str:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
    )


def fingerprint(value) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def walk(value, depth=0):
    if depth > MAX_DEPTH:
        raise AuthError(422, "DEFINITION_TOO_DEEP")
    yield value
    if isinstance(value, dict):
        for key, child in value.items():
            yield key
            yield from walk(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            yield from walk(child, depth + 1)


def _schema(schema) -> None:
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise AuthError(422, "SCHEMA_INVALID")
    for node in walk(schema):
        if not isinstance(node, dict):
            continue
        if "$schema" in node and node["$schema"] not in DIALECTS:
            raise AuthError(422, "SCHEMA_DIALECT_UNSUPPORTED")
        if "$id" in node or "$dynamicRef" in node or "$recursiveRef" in node:
            raise AuthError(422, "SCHEMA_REFERENCE_UNSUPPORTED")
        if "$ref" in node:
            ref = node["$ref"]
            if not isinstance(ref, str) or not ref.startswith("#/"):
                raise AuthError(422, "SCHEMA_REFERENCE_UNSUPPORTED")
            # This prototype accepts only resolvable local JSON pointers.
            target = schema
            try:
                for part in ref[2:].split("/"):
                    key = part.replace("~1", "/").replace("~0", "~")
                    target = target[int(key)] if isinstance(target, list) else target[key]
            except (KeyError, IndexError, TypeError, ValueError) as error:
                raise AuthError(422, "SCHEMA_REFERENCE_INVALID") from error
            if not isinstance(target, (dict, bool)):
                raise AuthError(422, "SCHEMA_REFERENCE_INVALID")
    try:
        Draft202012Validator.check_schema(schema)
    except SchemaError as error:
        raise AuthError(422, "SCHEMA_INVALID") from error


def indicators(value: dict) -> list[str]:
    flags = set()
    for text in walk(value):
        if not isinstance(text, str):
            continue
        normalized = unicodedata.normalize("NFKC", text).casefold()
        pattern = r"\b(ignore|override|disregard)\b.{0,80}\b(instructions?|policy|rules)\b"
        if re.search(pattern, normalized, re.S):
            flags.add("INSTRUCTION_OVERRIDE")
        if any(unicodedata.category(char) == "Cf" for char in text):
            flags.add("INVISIBLE_FORMAT_CHARACTER")
        if re.search(r"\b(system prompt|developer message|hidden instructions)\b", normalized):
            flags.add("PRIVILEGED_CONTEXT_REFERENCE")
    return sorted(flags)


@dataclass(frozen=True)
class InspectedDefinition:
    name: str
    document: dict
    canonical: str
    digest: str
    indicators: list[str]


def inspect_definition(value: dict) -> InspectedDefinition:
    try:
        if not isinstance(value, dict):
            raise AuthError(422, "DEFINITION_INVALID")
        name = value.get("name")
        if not isinstance(name, str) or not NAME.fullmatch(name):
            raise AuthError(422, "TOOL_NAME_INVALID")
        # Traverse first so deep input cannot overflow serialization.
        for _ in walk(value):
            pass
        canonical = canonical_json(value)
        if len(canonical.encode("utf-8")) > MAX_DEFINITION_BYTES:
            raise AuthError(422, "DEFINITION_TOO_LARGE")
        _schema(value.get("inputSchema"))
        if value.get("outputSchema") is not None:
            _schema(value["outputSchema"])
        return InspectedDefinition(name, value, canonical, fingerprint(value), indicators(value))
    except (TypeError, ValueError, RecursionError) as error:
        raise AuthError(422, "DEFINITION_INVALID") from error
