"""Strict, bounded data exchanged with untrusted model providers."""

import json
import re
from dataclasses import dataclass
from typing import Protocol

MAX_JSON = 524288
MAX_ARGS = 32768
MAX_TEXT = 8192
NAME = re.compile(r"[A-Za-z0-9_-]{1,64}")
CALL_ID = re.compile(r"[A-Za-z0-9_-]{1,128}")


class AgentError(Exception):
    """Fixed messages only; do not surface raw provider or transport errors."""


def encode(value, limit=MAX_JSON):
    try:
        result = json.dumps(
            value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
        )
        if len(result.encode("utf-8")) > limit:
            raise AgentError("DATA_LIMIT")
        return result
    except (ValueError, TypeError, RecursionError, UnicodeError) as error:
        raise AgentError("INVALID_JSON") from error


def decode(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise AgentError("DUPLICATE_JSON_KEY")
            result[key] = value
        return result

    def constant(_):
        raise AgentError("INVALID_JSON")

    try:
        value = json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)
        encode(value)
        return value
    except (ValueError, TypeError, RecursionError, UnicodeError) as error:
        raise AgentError("INVALID_JSON") from error


def guard(value, secrets):
    raw = encode(value)
    if any(secret and secret in raw for secret in secrets):
        raise AgentError("PROTECTED_DATA")
    return raw


@dataclass(frozen=True)
class Tool:
    alias: str
    name: str
    description: str
    schema: dict


@dataclass(frozen=True)
class Call:
    id: str
    alias: str
    arguments: str

    @classmethod
    def build(cls, identifier, alias, arguments):
        if not isinstance(identifier, str) or not CALL_ID.fullmatch(identifier):
            raise AgentError("INVALID_CALL_ID")
        if not isinstance(alias, str) or not NAME.fullmatch(alias):
            raise AgentError("INVALID_TOOL_NAME")
        if not isinstance(arguments, dict):
            raise AgentError("INVALID_ARGUMENTS")
        encoded = encode(arguments, MAX_ARGS)
        # Match the gateway's conservative depth limit, leaving room for its envelope.
        stack = [(arguments, 0)]
        while stack:
            node, depth = stack.pop()
            if depth > 12:
                raise AgentError("ARGUMENT_DEPTH")
            if isinstance(node, dict):
                stack.extend((child, depth + 1) for child in node.values())
            elif isinstance(node, list):
                stack.extend((child, depth + 1) for child in node)
        return cls(identifier, alias, encoded)


@dataclass(frozen=True)
class Reply:
    text: str
    call: Call | None = None


@dataclass(frozen=True)
class Exchange:
    reply: Reply
    result: str


class Provider(Protocol):
    async def complete(
        self, prompt: str, tools: tuple[Tool, ...], history: tuple[Exchange, ...]
    ) -> Reply: ...


class Gateway(Protocol):
    async def list_tools(self) -> list[dict]: ...

    async def call(self, name: str, arguments: dict, approval_id: str | None = None) -> dict: ...
