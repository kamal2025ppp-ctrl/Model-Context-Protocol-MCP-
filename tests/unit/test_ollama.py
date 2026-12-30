"""Exercise the native Ollama request and strict local planner response handling."""

import json
import unittest

import httpx

from ai_agent.contracts import AgentError, Tool
from ai_agent.ollama import ENDPOINT, MODEL, OllamaPlanner

TOOLS = (
    Tool(
        "tool_1",
        "lab.read_record",
        "Read a synthetic record",
        {"type": "object", "properties": {"record_id": {"type": "string"}}},
    ),
)


def response(calls=None, content="", **fields):
    message = {"role": "assistant", "content": content}
    if calls is not None:
        message["tool_calls"] = calls
    return {"model": MODEL, "done": True, "message": message, **fields}


def tool_call(name="tool_1", arguments=None):
    return {
        "function": {
            "name": name,
            "arguments": {"record_id": "F001"} if arguments is None else arguments,
        }
    }


class TestOllama(unittest.IsolatedAsyncioTestCase):
    async def test_local_native_tool_proposal(self):
        def handler(request):
            self.assertEqual(str(request.url), ENDPOINT)
            self.assertNotIn("authorization", request.headers)
            self.assertNotIn("cookie", request.headers)
            body = json.loads(request.content)
            self.assertEqual(body["model"], MODEL)
            self.assertFalse(body["think"])
            self.assertFalse(body["stream"])
            self.assertEqual(body["options"]["num_ctx"], 4096)
            self.assertEqual(len(body["messages"]), 2)
            self.assertEqual(body["tools"][0]["function"]["name"], "tool_1")
            self.assertNotIn("private-session", request.content.decode())
            return httpx.Response(200, json=response([tool_call()]))

        planner = OllamaPlanner(transport=httpx.MockTransport(handler))
        reply = await planner.propose("Read F001", TOOLS, protected=("private-session",))
        self.assertEqual(reply.call.alias, "tool_1")
        self.assertEqual(json.loads(reply.call.arguments), {"record_id": "F001"})

    async def test_text_only_and_secret_block(self):
        requests = []

        def handler(request):
            requests.append(request)
            return httpx.Response(200, json=response(content="مرحبا"))

        planner = OllamaPlanner(transport=httpx.MockTransport(handler))
        self.assertEqual((await planner.propose("مرحبا", ())).text, "مرحبا")
        with self.assertRaises(AgentError):
            await planner.propose("private-session", TOOLS, protected=("private-session",))
        self.assertEqual(len(requests), 1)

    async def test_reject_untrusted_replies(self):
        for data in (
            response([tool_call("invented_tool")]),
            response([tool_call(), tool_call()]),
            response([tool_call(arguments="{}")]),
            response(content="private-session"),
            response(content="partial", done_reason="length"),
            {**response(content="answer"), "model": "cloud-model"},
        ):
            with self.subTest(data=data):
                planner = OllamaPlanner(
                    transport=httpx.MockTransport(
                        lambda _, data=data: httpx.Response(200, json=data)
                    )
                )
                with self.assertRaises(AgentError):
                    await planner.propose("read", TOOLS, protected=("private-session",))

    async def test_redirect_is_never_followed(self):
        requests = []

        def handler(request):
            requests.append(request.url)
            return httpx.Response(307, headers={"Location": "https://example.com/api/chat"})

        planner = OllamaPlanner(transport=httpx.MockTransport(handler))
        with self.assertRaises(AgentError):
            await planner.propose("read", TOOLS)
        self.assertEqual(len(requests), 1)


def test_local_startup_requires_exact_tag_and_no_redirects():
    from ai_agent.ollama_ready import installed

    calls = []

    def handler(request):
        calls.append(str(request.url))
        if len(calls) == 1:
            return httpx.Response(302, headers={"Location": "https://example.test"})
        name = "qwen3:4b" if len(calls) == 2 else MODEL
        return httpx.Response(200, json={"models": [{"name": name}]})

    transport = httpx.MockTransport(handler)
    assert not installed(transport=transport)
    assert not installed(transport=transport)
    assert installed(transport=transport)
    assert calls == ["http://127.0.0.1:11434/api/tags"] * 3
