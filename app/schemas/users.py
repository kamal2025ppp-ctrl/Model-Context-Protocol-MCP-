"""Administrative user input contracts; never serialize password hashes."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator


class RoleCode(StrEnum):
    SYSTEM_ADMIN = "SYSTEM_ADMIN"
    SECURITY_ADMIN = "SECURITY_ADMIN"
    APPROVER = "APPROVER"
    AUDITOR = "AUDITOR"
    OPERATOR = "OPERATOR"


class UserSort(StrEnum):
    ID_ASC = "id_asc"
    ID_DESC = "id_desc"
    USERNAME_ASC = "username_asc"
    USERNAME_DESC = "username_desc"
    CREATED_ASC = "created_asc"
    CREATED_DESC = "created_desc"


class CreateUser(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=12, max_length=128)
    role: RoleCode


class UpdateUser(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str | None = Field(default=None, min_length=3, max_length=64)
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    role: RoleCode | None = None

    @model_validator(mode="after")
    def nonempty_patch(self):
        changes = self.model_dump(exclude_unset=True)
        if not changes or any(value is None for value in changes.values()):
            raise ValueError("Supply at least one non-null field")
        return self


class UserStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: StrictBool
