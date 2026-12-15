"""Synthetic localhost load; credentials come from the test environment."""

import os
from uuid import uuid4

from locust import HttpUser, constant_pacing, task
from locust.exception import StopUser


class GatewayUser(HttpUser):
    wait_time = constant_pacing(0.25)

    def on_start(self):
        if not self.host.startswith("http://127.0.0.1:"):
            raise StopUser()
        self.headers = {
            "Authorization": "Bearer " + os.environ["SENTINEL_TEST_CREDENTIAL"],
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-11-25",
        }
        with self.client.post(
            "/mcp",
            headers=self.headers,
            name="initialize",
            json={
                "jsonrpc": "2.0",
                "id": uuid4().hex,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "locust-fixture", "version": "1"},
                },
            },
            catch_response=True,
        ) as response:
            sid = response.headers.get("Mcp-Session-Id")
            if response.status_code != 200 or not sid:
                response.failure("Synthetic initialization failed")
                raise StopUser()
            self.headers["Mcp-Session-Id"] = sid
        with self.client.post(
            "/mcp",
            headers=self.headers,
            name="initialized",
            json={"jsonrpc": "2.0", "method": "notifications/initialized"},
            catch_response=True,
        ) as response:
            if response.status_code != 202:
                response.failure("Synthetic session setup failed")
                raise StopUser()

    @task
    def invoke(self):
        with self.client.post(
            "/mcp",
            headers=self.headers,
            name="tools/call",
            json={
                "jsonrpc": "2.0",
                "id": uuid4().hex,
                "method": "tools/call",
                "params": {
                    "name": os.environ["SENTINEL_TEST_TOOL"],
                    "arguments": {"value": "F001"},
                },
            },
            catch_response=True,
        ) as response:
            try:
                result = response.json()["result"]
                if (
                    response.status_code != 200
                    or result["isError"]
                    or result["structuredContent"] != {"result": "F001"}
                ):
                    response.failure("Synthetic tool result invalid")
            except (ValueError, KeyError, TypeError):
                response.failure("Synthetic protocol failure")

    def on_stop(self):
        if hasattr(self, "headers") and "Mcp-Session-Id" in self.headers:
            self.client.delete("/mcp", headers=self.headers, name="close")
