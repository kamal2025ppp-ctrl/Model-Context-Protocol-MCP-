"""Explicit version-bound review requests."""

from typing import Literal

from pydantic import Field, StrictBool

from app.schemas.registry import StrictModel


class ResourceBinding(StrictModel):
    action: Literal["read", "write"]
    resource_argument: str = Field(min_length=1, max_length=128)


class Review(StrictModel):
    expected_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    note: str = Field(min_length=1, max_length=500)


class Approve(Review):
    binding: ResourceBinding
    acknowledge_indicators: StrictBool = False


class ToolStatusChange(StrictModel):
    status: Literal["DISABLED", "SUSPENDED"]
