"""Maintenance request contracts."""

from typing import Literal

from pydantic import Field, StrictInt

from app.schemas.registry import StrictModel


class SettingsUpdate(StrictModel):
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    values: dict[str, StrictInt] = Field(min_length=1, max_length=8)


class ConfirmMaintenance(StrictModel):
    confirm: Literal[True]
