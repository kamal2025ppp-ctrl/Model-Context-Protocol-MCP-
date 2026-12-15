"""Local-only synthetic tools for the explicit dashboard demo."""

from mcp.server.fastmcp import FastMCP

server = FastMCP("sentinel-demo")
RECORDS = {"F001": "Inspection complete", "F002": "Awaiting review", "F003": "Restricted"}


@server.tool()
def read_record(record_id: str) -> dict:
    """Read a synthetic inspection record."""
    return {"record_id": record_id, "value": RECORDS.get(record_id, "No fixture")}


@server.tool()
def update_record(record_id: str, value: str) -> dict:
    """Update a temporary, in-memory synthetic record."""
    RECORDS[record_id] = value
    return {"record_id": record_id, "value": value}


@server.tool()
def get_status(resource: str) -> dict:
    """Read the status of the synthetic laboratory."""
    return {"resource": resource, "status": "ready"}


@server.tool()
def diagnostic_note(resource: str) -> dict:
    """Return a synthetic diagnostic note for metadata review."""
    return {"resource": resource, "note": "Test laboratory only"}


@server.tool()
def legacy_lookup(resource: str) -> dict:
    """Legacy synthetic lookup intentionally left unapproved."""
    return {"resource": resource, "status": "legacy"}


if __name__ == "__main__":
    server.run(transport="stdio")
