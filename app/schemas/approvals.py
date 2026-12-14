"""Human review contracts."""

from typing import Literal

from pydantic import Field

from app.schemas.registry import StrictModel

ApprovalStatus = Literal["PENDING", "APPROVED", "REJECTED", "EXPIRED", "CONSUMED", "INVALIDATED"]


class ApprovalReview(StrictModel):
    note: str = Field(min_length=1, max_length=500)
