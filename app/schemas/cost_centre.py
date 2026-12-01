from typing import Any

from datetime import datetime
from pydantic import BaseModel, Field, field_validator


class CostCentreCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)

    @field_validator("name", mode="before")
    @classmethod
    def trim_name(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class CostCentreBranchAssignment(BaseModel):
    branch_office_code: str = Field(min_length=2, max_length=30)


class CostCentreCreatedBy(BaseModel):
    full_name: str
    username: str
    role_code: str
    role_name: str


class CostCentreSummary(BaseModel):
    id: int
    code: str
    name: str
    locked: bool
    created_at: datetime
    created_by: CostCentreCreatedBy


class BranchOfficeOut(BaseModel):
    id: int
    code: str
    name: str
    office_type: str
    parent_code: str | None
    state_code: str | None
    state_name: str | None
    district_code: str | None
    district_name: str | None
    status: str


class CostCentreOut(CostCentreSummary):
    branch_office_code: str | None
    branch_office_name: str | None
    branch_office: BranchOfficeOut | None
