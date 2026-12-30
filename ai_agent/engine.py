"""Bounded agent state machine. The gateway, not the model, authorizes execution."""

import asyncio
from dataclasses import dataclass
from uuid import UUID

from ai_agent.contracts import (
    MAX_ARGS,
    MAX_TEXT,
    AgentError,
    Call,
    Exchange,
    Gateway,
    Provider,
    Reply,
    Tool,
    decode,
    encode,
)
from ai_agent.dlp import dlp_guard

MAX_TOOLS = 64
MAX_CALLS = 4
RECEIPT = '{"status":"succeeded","result_withheld":true}'


@dataclass(frozen=True)
class Outcome:
    status: str
    text: str = ""
    call_id: str = ""
    approval_id: str = ""
    tool: str = ""
    arguments: str = ""
    completed_calls: int = 0
    call_ids: tuple[str, ...] = ()


@dataclass(frozen=True)
class Pending:
    tool: str
    reply: Reply
    approval_id: str


def catalog(items):
    if not isinstance(items, list) or len(items) > MAX_TOOLS:
        raise AgentError("CATALOG_LIMIT")
    tools = []
    seen = set()
    for index, item in enumerate(items, 1):
        if not isinstance(item, dict):
            raise AgentError("INVALID_CATALOG")
        name = item.get("name")
        schema = item.get("inputSchema")
        description = item.get("description") or ""
        if (
            not isinstance(name, str)
            or not name
            or len(name) > 128
            or name in seen
            or not isinstance(description, str)
            or not isinstance(schema, dict)
            or schema.get("type") != "object"
        ):
            raise AgentError("INVALID_CATALOG")
        seen.add(name)
        # A provider-safe alias is resolved only against this gateway-issued catalog.
        label = name + ": " + description
        if len(label.encode("utf-8")) > MAX_TEXT:
            raise AgentError("CATALOG_LIMIT")
        tools.append(Tool(f"tool_{index}", name, label, decode(encode(schema, MAX_ARGS))))
    encode(items, 131072)
    return tuple(tools)


def released(result):
    """Validate released data locally before creating a content-free receipt."""
    if not isinstance(result, dict) or not isinstance(result.get("_meta"), dict):
        raise AgentError("INVALID_GATEWAY_RESULT")
    metadata = result["_meta"]
    if (
        metadata.get("sentinelDecision") != "ALLOW"
        or metadata.get("sentinelExecutionStatus") != "SUCCEEDED"
        or metadata.get("sentinelResponseStatus") != "RELEASED"
        or result.get("isError") is not False
    ):
        raise AgentError("RESULT_NOT_RELEASED")
    supplied = result.get("structuredContent")
    if supplied is not None:
        if not isinstance(supplied, dict):
            raise AgentError("INVALID_GATEWAY_RESULT")
        return encode({"structuredContent": supplied}, 262144)
    content = result.get("content")
    if not isinstance(content, list) or not all(
        isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str)
        for item in content
    ):
        raise AgentError("INVALID_GATEWAY_RESULT")
    return encode({"content": [{"type": "text", "text": item["text"]} for item in content]}, 262144)


def approval_identifier(value):
    try:
        if isinstance(value, str) and str(UUID(value)) == value:
            return value
    except ValueError:
        pass
    raise AgentError("INVALID_APPROVAL_ID")


class Agent:
    """One task at a time; pending approvals are memory-only and require explicit resume."""

    def __init__(self, gateway: Gateway, provider: Provider, *, protected=(), confirm=None):
        self._confirm = confirm
        self._gateway = gateway
        self._provider = provider
        self._protected = tuple(protected)
        self._lock = asyncio.Lock()
        self._pending = None
        self._prompt = ""
        self._tools = ()
        self._history = []
        self._seen = set()
        self._calls = 0
        self._completed = 0
        self._call_ids = []

    def _reset(self):
        self._pending = None
        self._prompt = ""
        self._tools = ()
        self._history = []
        self._seen = set()
        self._calls = 0
        self._completed = 0
        self._call_ids = []

    def _finish(self, status, text="", call_id=""):
        result = Outcome(
            status,
            text,
            call_id or (self._call_ids[-1] if self._call_ids else ""),
            completed_calls=self._completed,
            call_ids=tuple(self._call_ids),
        )
        self._reset()
        return result

    async def run(self, prompt):
        async with self._lock:
            if self._pending:
                return Outcome("PENDING_EXISTS", "Resume or cancel the pending request first.")
            self._reset()
            try:
                if not isinstance(prompt, str) or not prompt.strip():
                    raise AgentError("EMPTY_PROMPT")
                if len(prompt.encode("utf-8")) > MAX_TEXT:
                    raise AgentError("PROMPT_LIMIT")
                dlp_guard(prompt, self._protected)
                self._prompt = prompt
                self._tools = catalog(await self._gateway.list_tools())
                dlp_guard(
                    [
                        {"name": t.name, "description": t.description, "schema": t.schema}
                        for t in self._tools
                    ],
                    self._protected,
                )
                if not self._tools:
                    return self._finish("NO_AUTHORIZED_TOOLS")
                return await self._advance()
            except AgentError as error:
                return self._finish("STOPPED", str(error))
            except Exception:
                return self._finish("STOPPED", "GATEWAY_OR_PROVIDER_FAILED")

    async def cancel(self):
        async with self._lock:
            # Local cancellation does not claim to revoke the server-side approval.
            return self._finish(
                "CANCELLED", "Local task discarded; review the dashboard if needed."
            )

    async def resume(self):
        """Only the human-facing application calls this; the model cannot."""
        async with self._lock:
            pending = self._pending
            if pending is None:
                return Outcome("NO_PENDING_REQUEST")
            # Consume local pending state BEFORE any retry; never auto-retry an uncertain write.
            self._pending = None
            try:
                outcome = await self._dispatch(pending.tool, pending.reply, pending.approval_id)
                if outcome is not None:
                    return outcome
                return await self._advance()
            except AgentError as error:
                return self._finish("STOPPED", str(error))
            except Exception:
                return self._finish("STOPPED", "GATEWAY_OR_PROVIDER_FAILED")

    async def _advance(self):
        # A final answer is permitted after the last tool, but no further execution.
        while True:
            reply = await self._provider.complete(self._prompt, self._tools, tuple(self._history))
            if not isinstance(reply, Reply) or not isinstance(reply.text, str):
                raise AgentError("INVALID_MODEL_REPLY")
            if len(reply.text.encode("utf-8")) > MAX_TEXT:
                raise AgentError("INVALID_MODEL_REPLY")
            dlp_guard(reply.text, self._protected)
            call = reply.call
            if call is None:
                return self._finish("ANSWER", reply.text)
            if not isinstance(call, Call):
                raise AgentError("INVALID_MODEL_REPLY")
            # Revalidate even a provider implementing our protocol directly.
            call = Call.build(call.id, call.alias, decode(call.arguments))
            if self._calls >= MAX_CALLS:
                return self._finish("TOOL_CALL_LIMIT")
            tool = next((item for item in self._tools if item.alias == call.alias), None)
            if tool is None:
                return self._finish("UNKNOWN_TOOL")
            args = decode(call.arguments)
            dlp_guard(args, self._protected)
            # Prevent repeating an identical operation (including differently ordered JSON keys).
            key = (tool.name, encode(args, MAX_ARGS))
            if key in self._seen or any(item.reply.call.id == call.id for item in self._history):
                return self._finish("REPEATED_TOOL_CALL")
            if self._confirm is not None and await self._confirm(tool.name, args) is not True:
                return self._finish("CANCELLED")
            self._seen.add(key)
            self._calls += 1
            outcome = await self._dispatch(tool.name, Reply(reply.text, call))
            if outcome is not None:
                return outcome

    async def _dispatch(self, name, reply, approval_id=None):
        try:
            result = await self._gateway.call(name, decode(reply.call.arguments), approval_id)
        except Exception:
            # A transport failure could occur after side effects. Never retry automatically.
            return self._finish("UNKNOWN_EXECUTION", "Inspect the gateway audit before retrying.")
        if not isinstance(result, dict) or not isinstance(result.get("_meta"), dict):
            return self._finish("UNKNOWN_EXECUTION", "Missing gateway decision; inspect audit.")
        meta = result["_meta"]
        call_id = meta.get("sentinelCallId")
        if not isinstance(call_id, (str, int)) or isinstance(call_id, bool):
            return self._finish("UNKNOWN_EXECUTION", "Missing gateway call ID; inspect audit.")
        call_id = str(call_id)
        if not call_id or len(call_id) > 128:
            return self._finish("UNKNOWN_EXECUTION", "Invalid gateway call ID; inspect audit.")
        self._call_ids.append(call_id)
        decision = meta.get("sentinelDecision")
        if decision == "REQUIRE_APPROVAL":
            # A second approval request on resume must not create an unbounded retry loop.
            if approval_id is not None:
                return self._finish("APPROVAL_NOT_EXECUTED", call_id=call_id)
            identifier = approval_identifier(meta.get("sentinelApprovalId"))
            self._pending = Pending(name, reply, identifier)
            return Outcome(
                "REQUIRE_APPROVAL",
                call_id=call_id,
                approval_id=identifier,
                tool=name,
                arguments=reply.call.arguments,
                completed_calls=self._completed,
                call_ids=tuple(self._call_ids),
            )
        if decision == "DENY":
            return self._finish("DENIED", call_id=call_id)
        if decision != "ALLOW":
            return self._finish("UNKNOWN_EXECUTION", call_id=call_id)
        if meta.get("sentinelExecutionStatus") == "SUCCEEDED":
            self._completed += 1
        if meta.get("sentinelResponseStatus") == "BLOCKED":
            return self._finish("RESPONSE_BLOCKED", call_id=call_id)
        if meta.get("sentinelExecutionStatus") == "UNKNOWN":
            return self._finish("UNKNOWN_EXECUTION", call_id=call_id)
        try:
            content = released(result)
            dlp_guard(content, self._protected)
        except AgentError:
            return self._finish("RESULT_NOT_RELEASED", call_id=call_id)
        self._history.append(Exchange(reply, RECEIPT))
        return None
