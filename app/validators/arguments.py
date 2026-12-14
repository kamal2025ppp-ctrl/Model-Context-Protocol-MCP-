"""Conservative schema subset for bounded call-time validation."""

import json
import re

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError

from app.authentication.errors import AuthError
from app.discovery.definitions import inspect_definition, walk
from app.schemas.discovery import ResourceBinding

RESOURCE = re.compile(r"[A-Za-z0-9_.:-]{1,128}")
# Regexes, references and combinators can cause unbounded validation work.
UNSUPPORTED = {
    "$ref",
    "$dynamicRef",
    "pattern",
    "patternProperties",
    "allOf",
    "anyOf",
    "oneOf",
    "not",
    "if",
    "then",
    "else",
    "dependentSchemas",
    "contains",
    "uniqueItems",
    "format",
    "multipleOf",
    "unevaluatedProperties",
    "unevaluatedItems",
}


def validate_arguments(document: dict, binding_json: str | None, arguments: dict):
    item = inspect_definition(document)
    schema = item.document["inputSchema"]
    for node in walk(schema):
        if isinstance(node, dict) and UNSUPPORTED.intersection(node):
            raise AuthError(422, "SCHEMA_COMPLEXITY_UNSUPPORTED")
    if set(arguments) - set(schema.get("properties", {})):
        raise AuthError(422, "INVALID_SCHEMA")
    try:
        Draft202012Validator(schema).validate(arguments)
    except (ValidationError, ValueError, RecursionError, OverflowError) as error:
        raise AuthError(422, "INVALID_SCHEMA") from error
    try:
        binding = ResourceBinding.model_validate(json.loads(binding_json or "null"))
    except (ValueError, TypeError) as error:
        raise AuthError(422, "RESOURCE_BINDING_INVALID") from error
    if binding.resource_argument not in schema.get("required", []):
        raise AuthError(422, "RESOURCE_BINDING_INVALID")
    value = arguments.get(binding.resource_argument)
    if type(value) not in (str, int) or not RESOURCE.fullmatch(str(value)):
        raise AuthError(422, "RESOURCE_INVALID")
    return binding.action, str(value)
