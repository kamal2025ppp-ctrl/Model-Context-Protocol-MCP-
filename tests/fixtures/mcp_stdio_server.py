"""Synthetic subprocess fixture, never registered by default."""

from mcp.server.fastmcp import FastMCP

server = FastMCP("registry-test")


@server.tool()
def fixture_echo(value: str) -> str:
    return value


if __name__ == "__main__":
    server.run(transport="stdio")
