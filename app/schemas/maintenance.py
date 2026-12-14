"""Maintenance request contracts."""

from pydantic import Field, StrictBool, StrictInt, field_validator

from app.schemas.registry import StrictModel


class SettingsUpdate(StrictModel):
    expected_revision: str = Field(pattern=r"^[0-9a-f]{64}$")
    values: dict[str, StrictInt] = Field(min_length=1, max_length=8)


class ConfirmMaintenance(StrictModel):
    confirm: StrictBool

    @field_validator("confirm")
    @classmethod
    def confirmed(cls, value):
        if not value:
            raise ValueError("Explicit confirmation required")
        return value
