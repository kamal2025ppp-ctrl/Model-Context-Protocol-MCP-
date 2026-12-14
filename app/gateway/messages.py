"""Strict bounded JSON-RPC decoding for the local MCP transport."""

import json
import math

from app.authentication.errors import AuthError

MAX_BYTES = 65536
MAX_DEPTH = 16


class RpcError(Exception):
    def __init__(self, code: int, message: str, request_id=None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.request_id = request_id


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _constant(_):
    raise ValueError("Non-finite JSON number")


def _depth(value, depth=0):
    if depth > MAX_DEPTH:
        raise ValueError("JSON depth exceeded")
    if isinstance(value, dict):
        for key, child in value.items():
            key.encode("utf-8")
            _depth(child, depth + 1)
    elif isinstance(value, list):
        for child in value:
            _depth(child, depth + 1)
    elif isinstance(value, float) and not math.isfinite(value):
        raise ValueError("Non-finite JSON number")
    elif isinstance(value, str):
        value.encode("utf-8")


def decode(body: bytes) -> dict:
    if len(body) > MAX_BYTES:
        raise AuthError(413, "REQUEST_TOO_LARGE")
    try:
        value = json.loads(body.decode("utf-8"), object_pairs_hook=_pairs, parse_constant=_constant)
        _depth(value)
    except (ValueError, RecursionError, UnicodeError) as error:
        raise RpcError(-32700, "Invalid JSON") from error
    if not isinstance(value, dict):
        raise RpcError(-32600, "Invalid Request")
    request_id = value.get("id")
    if "id" in value and (
        type(request_id) not in (str, int)
        or isinstance(request_id, str)
        and len(request_id) > 128
    ):
        raise RpcError(-32600, "Invalid Request")
    if (
        value.get("jsonrpc") != "2.0"
        or not isinstance(value.get("method"), str)
        or not value["method"]
        or set(value) - {"jsonrpc", "id", "method", "params"}
    ):
        raise RpcError(-32600, "Invalid Request", request_id)
    if "params" in value and not isinstance(value["params"], dict):
        raise RpcError(-32602, "Invalid params", request_id)
    return value


def result(request_id, payload):
    return {"jsonrpc": "2.0", "id": request_id, "result": payload}


def error_response(error: RpcError):
    return {
        "jsonrpc": "2.0",
        "id": error.request_id,
        "error": {"code": error.code, "message": error.message},
    }
