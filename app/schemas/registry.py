"""Input contracts for the local MCP registry."""

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AgentCreate(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    owner_id: int = Field(gt=0, strict=True)


class AgentUpdate(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    owner_id: int | None = Field(default=None, gt=0, strict=True)

    @model_validator(mode="after")
    def nonempty(self):
        fields = self.model_dump(exclude_unset=True)
        if not fields or any(value is None for value in fields.values()):
            raise ValueError("Specify at least one non-null field")
        return self


class AgentStatus(StrictModel):
    is_active: StrictBool


class ServerCreate(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    profile_key: str = Field(min_length=1, max_length=64)


class ServerUpdate(StrictModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_enabled: StrictBool | None = None

    @model_validator(mode="after")
    def nonempty(self):
        fields = self.model_dump(exclude_unset=True)
        if not fields or any(value is None for value in fields.values()):
            raise ValueError("Specify at least one non-null field")
        return self
