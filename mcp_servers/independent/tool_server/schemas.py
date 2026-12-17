"""Explicit structured MCP result contracts compatible with Sentinel's schema subset."""

from pydantic import BaseModel


class RecordResult(BaseModel):
    record_id: str
    value: str


class SearchResult(BaseModel):
    workspace_id: str
    # Keep the generated schema inline; nested models would introduce $ref,
    # which Sentinel intentionally rejects during call-time admission.
    items: list[dict[str, str]]
    total: int
    limit: int
    offset: int


class DeleteResult(BaseModel):
    record_id: str
    deleted: bool


class StatisticsResult(BaseModel):
    workspace_id: str
    record_count: int


class ReportResult(BaseModel):
    report_type: str
    workspace_id: str
    record_count: int
