
from datetime import datetime, date
from decimal import Decimal
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class LandCreate(BaseModel):
    farmer_id: int = Field(gt=0)

    survey_number: str = Field(min_length=1, max_length=50)
    sub_division_number: str = "0"

    village: str
    taluk: str
    district: str

    panchayat: Optional[str] = None
    state: str = "Kerala"
    pincode: Optional[str] = None

    ownership_type: str

    owner_name: Optional[str] = None

    lease_start_date: Optional[date] = None
    lease_end_date: Optional[date] = None

    total_area: Decimal = Field(gt=0)
    cultivable_area: Decimal = Field(ge=0)

    area_unit: str = "ACRE"

    land_type: Optional[str] = None
    soil_type: Optional[str] = None
    irrigation_type: Optional[str] = None
    water_source: Optional[str] = None

    has_electricity: bool = False

    land_document_key: Optional[str] = None

    remarks: Optional[str] = None


class LandUpdate(BaseModel):
    survey_number: Optional[str] = None
    sub_division_number: Optional[str] = None

    village: Optional[str] = None
    taluk: Optional[str] = None
    district: Optional[str] = None

    panchayat: Optional[str] = None
    state: Optional[str] = None
    pincode: Optional[str] = None

    ownership_type: Optional[str] = None
    owner_name: Optional[str] = None

    lease_start_date: Optional[date] = None
    lease_end_date: Optional[date] = None

    total_area: Optional[Decimal] = Field(default=None, gt=0)
    cultivable_area: Optional[Decimal] = Field(default=None, ge=0)

    area_unit: Optional[str] = None

    land_type: Optional[str] = None
    soil_type: Optional[str] = None
    irrigation_type: Optional[str] = None
    water_source: Optional[str] = None

    has_electricity: Optional[bool] = None
    remarks: Optional[str] = None


class LandVerification(BaseModel):
    verification_status: str
    verification_remarks: Optional[str] = None


class LandResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    farmer_id: int
    branch_office_id: int

    survey_number: str
    sub_division_number: str

    village: str
    taluk: str
    district: str
    panchayat: Optional[str]
    state: str
    pincode: Optional[str]

    ownership_type: str
    owner_name: Optional[str]

    lease_start_date: Optional[date]
    lease_end_date: Optional[date]

    total_area: Decimal
    cultivable_area: Decimal
    area_unit: str

    land_type: Optional[str]
    soil_type: Optional[str]
    irrigation_type: Optional[str]
    water_source: Optional[str]

    has_electricity: bool

    land_document_key: Optional[str]

    verification_status: str
    verified_by: Optional[int]
    verified_at: Optional[datetime]
    verification_remarks: Optional[str]

    remarks: Optional[str]
    is_active: bool

    created_by: int
    created_at: datetime
    updated_at: datetime
