from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.cost_centre import CostCentreSummary


OfficeType = Literal[
    "central",
    "state",
    "district",
    "branch",
    "shop",
    "warehouse",
    "collection_centre",
]


class OfficeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=150)
    office_type: OfficeType
    parent_code: str | None = Field(default=None, max_length=30)


class OfficeNameUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=150)


class OfficeStatusUpdate(BaseModel):
    status: Literal["active", "inactive"]


class OfficeOut(BaseModel):
    id: int
    code: str
    account_number_code: str | None
    name: str
    office_type: str
    parent_code: str | None
    state_code: str | None
    state_name: str | None
    district_code: str | None
    district_name: str | None
    cost_centre_code: str | None
    cost_centre_name: str | None
    cost_centre: CostCentreSummary | None
    status: str