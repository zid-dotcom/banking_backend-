
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


VALID_SEASONS = {
    "KHARIF",
    "RABI",
    "SUMMER",
    "OTHER",
}

VALID_AREA_UNITS = {
    "ACRE",
    "HECTARE",
    "CENT",
    "SQUARE_METER",
}

VALID_YIELD_UNITS = {
    "KG",
    "QUINTAL",
    "TON",
}

VALID_STATUSES = {
    "DRAFT",
    "SUBMITTED",
    "APPROVED",
    "REJECTED",
    "COMPLETED",
    "CANCELLED",
}


class CultivationCreate(BaseModel):

    farmer_id: int = Field(gt=0)
    land_id: int = Field(gt=0)
    crop_id: int = Field(gt=0)

    season: str = Field(min_length=2, max_length=30)

    financial_year: Optional[str] = Field(
        default=None,
        max_length=20,
    )

    start_date: date

    expected_harvest_date: Optional[date] = None

    cultivated_area: Decimal = Field(
        gt=0,
        max_digits=12,
        decimal_places=3,
    )

    area_unit: str = "ACRE"

    expected_yield: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=3,
    )

    yield_unit: str = "KG"

    remarks: Optional[str] = None

    @field_validator("season", mode="before")
    @classmethod
    def validate_season(cls, value):
        value = str(value).strip().upper()

        if value not in VALID_SEASONS:
            raise ValueError("Invalid cultivation season")

        return value

    @field_validator("area_unit", mode="before")
    @classmethod
    def validate_area_unit(cls, value):
        value = str(value).strip().upper()

        if value not in VALID_AREA_UNITS:
            raise ValueError("Invalid area unit")

        return value

    @field_validator("yield_unit", mode="before")
    @classmethod
    def validate_yield_unit(cls, value):
        value = str(value).strip().upper()

        if value not in VALID_YIELD_UNITS:
            raise ValueError("Invalid yield unit")

        return value

    @model_validator(mode="after")
    def validate_dates(self):
        if (
            self.expected_harvest_date
            and self.expected_harvest_date < self.start_date
        ):
            raise ValueError(
                "Expected harvest date cannot be before start date"
            )

        return self


class CultivationUpdate(BaseModel):

    land_id: Optional[int] = Field(default=None, gt=0)
    crop_id: Optional[int] = Field(default=None, gt=0)

    season: Optional[str] = None
    financial_year: Optional[str] = None

    start_date: Optional[date] = None
    expected_harvest_date: Optional[date] = None
    actual_harvest_date: Optional[date] = None

    cultivated_area: Optional[Decimal] = Field(
        default=None,
        gt=0,
        max_digits=12,
        decimal_places=3,
    )

    area_unit: Optional[str] = None

    expected_yield: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=3,
    )

    actual_yield: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=3,
    )

    yield_unit: Optional[str] = None

    remarks: Optional[str] = None

    @field_validator("season", mode="before")
    @classmethod
    def validate_season(cls, value):
        if value is None:
            return value

        value = str(value).strip().upper()

        if value not in VALID_SEASONS:
            raise ValueError("Invalid cultivation season")

        return value

    @field_validator("area_unit", mode="before")
    @classmethod
    def validate_area_unit(cls, value):
        if value is None:
            return value

        value = str(value).strip().upper()

        if value not in VALID_AREA_UNITS:
            raise ValueError("Invalid area unit")

        return value

    @field_validator("yield_unit", mode="before")
    @classmethod
    def validate_yield_unit(cls, value):
        if value is None:
            return value

        value = str(value).strip().upper()

        if value not in VALID_YIELD_UNITS:
            raise ValueError("Invalid yield unit")

        return value

    @model_validator(mode="after")
    def validate_dates(self):
        if (
            self.start_date
            and self.expected_harvest_date
            and self.expected_harvest_date < self.start_date
        ):
            raise ValueError(
                "Expected harvest date cannot be before start date"
            )

        return self


class CultivationStatusUpdate(BaseModel):

    status: str

    rejection_reason: Optional[str] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        value = value.strip().upper()

        if value not in VALID_STATUSES:
            raise ValueError("Invalid cultivation status")

        return value

    @model_validator(mode="after")
    def validate_rejection(self):
        if (
            self.status == "REJECTED"
            and not self.rejection_reason
        ):
            raise ValueError(
                "Rejection reason is required"
            )

        return self


class CultivationResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    cultivation_code: str

    farmer_id: int
    land_id: int
    crop_id: int

    season: str
    financial_year: Optional[str]

    start_date: date
    expected_harvest_date: Optional[date]
    actual_harvest_date: Optional[date]

    cultivated_area: Decimal
    area_unit: str

    expected_yield: Optional[Decimal]
    actual_yield: Optional[Decimal]
    yield_unit: str

    status: str

    remarks: Optional[str]
    rejection_reason: Optional[str]

    created_by: Optional[int]
    updated_by: Optional[int]
    approved_by: Optional[int]

    approved_at: Optional[datetime]

    created_at: datetime
    updated_at: datetime
