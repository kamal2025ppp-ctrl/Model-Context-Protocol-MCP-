"""Official MCP SDK client; authorization and execution remain in Sentinel."""

from contextlib import asynccontextmanager
from datetime import timedelta
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

DEFAULT_ENDPOINT = "http://127.0.0.1:8000/mcp"
PROTOCOL = "2025-11-25"


def validate_endpoint(endpoint: str) -> str:
    url = urlsplit(endpoint)
    if (
        url.scheme != "http"
        or url.hostname not in {"127.0.0.1", "localhost"}
        or url.username is not None
        or url.password is not None
        or url.path != "/mcp"
        or url.query
        or url.fragment
        or url.port is None
    ):
        raise ValueError("Use the local Sentinel endpoint, e.g. " + DEFAULT_ENDPOINT)
    return endpoint


class SentinelClient:
    def __init__(self, session: ClientSession):
        self.session = session

    async def list_tools(self) -> list[dict]:
        # The restricted Sentinel profile publishes a complete bounded catalog.
        result = await self.session.list_tools()
        if result.nextCursor is not None:
            raise RuntimeError("Unexpected paginated gateway catalog")
        return [item.model_dump(by_alias=True, exclude_none=True) for item in result.tools]

    async def call(self, name: str, arguments: dict, approval_id: str | None = None) -> dict:
        if not isinstance(arguments, dict):
            raise ValueError("Tool arguments must be a JSON object")
        meta = None
        if approval_id is not None:
            if str(UUID(approval_id)) != approval_id:
                raise ValueError("Invalid approval identifier")
            meta = {"sentinelApprovalId": approval_id}
        # No automatic retry of tool calls, including writes with uncertain outcomes.
        result = await self.session.call_tool(name, arguments, meta=meta)
        return result.model_dump(by_alias=True, exclude_none=True)


@asynccontextmanager
async def connect(endpoint: str, credential: str):
    endpoint = validate_endpoint(endpoint)
    if not credential or any(c.isspace() for c in credential):
        raise ValueError("A valid agent credential is required")
    async with httpx.AsyncClient(
        headers={"Authorization": "Bearer " + credential},
        timeout=30,
        trust_env=False,
        follow_redirects=False,
    ) as http:
        async with streamable_http_client(endpoint, http_client=http) as (
            reader,
            writer,
            _,
        ):
            async with ClientSession(
                reader, writer, read_timeout_seconds=timedelta(seconds=30)
            ) as session:
                initialized = await session.initialize()
                if initialized.protocolVersion != PROTOCOL:
                    raise RuntimeError("Unsupported MCP protocol")
                yield SentinelClient(session)
