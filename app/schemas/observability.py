"""Typed review and filter contracts."""

from typing import Literal

from app.schemas.registry import StrictModel


class EventReview(StrictModel):
    reason: Literal["CONFIRMED", "FALSE_POSITIVE", "MITIGATED", "OTHER"]
