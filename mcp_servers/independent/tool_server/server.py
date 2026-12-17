"""Official MCP SDK registration; no network listener or policy bypass."""

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from tool_server.schemas import (
    DeleteResult,
    RecordResult,
    ReportResult,
    SearchResult,
    StatisticsResult,
)
from tool_server.store import Store


def create_server(store: Store) -> FastMCP:
    server = FastMCP("sentinel-independent-tools")

    @server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
    def read_record(record_id: str) -> RecordResult:
        """Read one synthetic laboratory record by identifier."""
        return RecordResult.model_validate(store.read(record_id))

    @server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
    def search_records(workspace_id: str, query: str = "", limit: int = 20, offset: int = 0) -> SearchResult:
        """Search the local laboratory inventory with bounded pagination."""
        return SearchResult.model_validate(store.search(workspace_id, query, limit, offset))

    @server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False))
    def create_record(record_id: str, value: str) -> RecordResult:
        """Create a new synthetic record; reject an existing identifier."""
        return RecordResult.model_validate(store.create(record_id, value))

    @server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False))
    def update_record(record_id: str, value: str) -> RecordResult:
        """Replace the value of an existing synthetic record."""
        return RecordResult.model_validate(store.update(record_id, value))

    @server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=True, openWorldHint=False))
    def delete_record(record_id: str) -> DeleteResult:
        """Delete one existing synthetic record."""
        return DeleteResult.model_validate(store.delete(record_id))

    @server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
    def get_statistics(workspace_id: str) -> StatisticsResult:
        """Return the actual record count for the synthetic laboratory."""
        return StatisticsResult.model_validate(store.statistics(workspace_id))

    @server.tool(structured_output=True, annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
    def generate_report(workspace_id: str) -> ReportResult:
        """Return a read-only inventory summary as structured data."""
        return ReportResult.model_validate(store.report(workspace_id))

    return server
