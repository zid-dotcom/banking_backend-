from typing import Literal

from pydantic import BaseModel, Field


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
    code: str = Field(min_length=2, max_length=30)
    name: str = Field(min_length=2, max_length=150)
    office_type: OfficeType
    parent_code: str | None = Field(default=None, max_length=30)
    cost_centre: str | None = Field(default=None, max_length=50)


class OfficeNameUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=150)


class OfficeStatusUpdate(BaseModel):
    status: Literal["active", "inactive"]


class OfficeOut(BaseModel):
    id: int
    code: str
    name: str
    office_type: str
    parent_code: str | None
    state_code: str | None
    district_code: str | None
    cost_centre: str | None
    status: str