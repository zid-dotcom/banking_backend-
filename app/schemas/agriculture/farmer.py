
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field
from typing import Optional


class FarmerCreate(BaseModel):
    member_application_id: int = Field(gt=0)

    farming_type: str = "OWNER"

    occupation: Optional[str] = None

    agricultural_experience_years: Optional[int] = Field(
        default=None,
        ge=0,
        le=100,
    )

    village: Optional[str] = None
    panchayat: Optional[str] = None
    taluk: Optional[str] = None
    district: Optional[str] = None
    state: Optional[str] = "Kerala"
    pincode: Optional[str] = None

    alternative_phone: Optional[str] = None
    remarks: Optional[str] = None


class FarmerUpdate(BaseModel):
    farming_type: Optional[str] = None
    occupation: Optional[str] = None

    agricultural_experience_years: Optional[int] = Field(
        default=None,
        ge=0,
        le=100,
    )

    village: Optional[str] = None
    panchayat: Optional[str] = None
    taluk: Optional[str] = None
    district: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None

    alternative_phone: Optional[str] = None
    remarks: Optional[str] = None


class FarmerResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    farmer_code: str
    member_application_id: int
    branch_office_id: int

    farming_type: str
    occupation: Optional[str]
    agricultural_experience_years: Optional[int]

    village: Optional[str]
    panchayat: Optional[str]
    taluk: Optional[str]
    district: Optional[str]
    state: Optional[str]
    pincode: Optional[str]

    alternative_phone: Optional[str]
    remarks: Optional[str]

    status: str

    created_by: int
    created_at: datetime
    updated_at: datetime
