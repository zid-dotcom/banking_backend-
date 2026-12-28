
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


VALID_QUALITY_GRADES = {
    "GRADE_A",
    "GRADE_B",
    "GRADE_C",
    "OTHER",
}

VALID_HARVEST_UNITS = {
    "KG",
    "QUINTAL",
    "TON",
}

VALID_HARVEST_STATUSES = {
    "DRAFT",
    "SUBMITTED",
    "APPROVED",
    "REJECTED",
    "CANCELLED",
}


class HarvestCreate(BaseModel):

    cultivation_id: int = Field(gt=0)

    harvest_date: date

    harvested_quantity: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=3,
    )

    marketable_quantity: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        max_digits=14,
        decimal_places=3,
    )

    damaged_quantity: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        max_digits=14,
        decimal_places=3,
    )

    rejected_quantity: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        max_digits=14,
        decimal_places=3,
    )

    unit: str = "KG"

    quality_grade: str = "OTHER"

    moisture_percentage: Optional[Decimal] = Field(
        default=None,
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
    )

    storage_type: Optional[str] = Field(
        default=None,
        max_length=50,
    )

    storage_location: Optional[str] = Field(
        default=None,
        max_length=250,
    )

    storage_remarks: Optional[str] = None

    remarks: Optional[str] = None

    @field_validator("unit", mode="before")
    @classmethod
    def validate_unit(cls, value):

        value = str(value).strip().upper()

        if value not in VALID_HARVEST_UNITS:
            raise ValueError("Invalid harvest unit")

        return value

    @field_validator("quality_grade", mode="before")
    @classmethod
    def validate_quality_grade(cls, value):

        value = str(value).strip().upper()

        if value not in VALID_QUALITY_GRADES:
            raise ValueError("Invalid quality grade")

        return value

    @model_validator(mode="after")
    def validate_quantities(self):

        classified_quantity = (
            self.marketable_quantity
            + self.damaged_quantity
            + self.rejected_quantity
        )

        if classified_quantity > self.harvested_quantity:
            raise ValueError(
                "Marketable, damaged and rejected quantities "
                "cannot exceed harvested quantity"
            )

        return self


class HarvestUpdate(BaseModel):

    harvest_date: Optional[date] = None

    harvested_quantity: Optional[Decimal] = Field(
        default=None,
        gt=0,
        max_digits=14,
        decimal_places=3,
    )

    marketable_quantity: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=3,
    )

    damaged_quantity: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=3,
    )

    rejected_quantity: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=3,
    )

    unit: Optional[str] = None

    quality_grade: Optional[str] = None

    moisture_percentage: Optional[Decimal] = Field(
        default=None,
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
    )

    storage_type: Optional[str] = Field(
        default=None,
        max_length=50,
    )

    storage_location: Optional[str] = Field(
        default=None,
        max_length=250,
    )

    storage_remarks: Optional[str] = None

    remarks: Optional[str] = None

    @field_validator("unit", mode="before")
    @classmethod
    def validate_unit(cls, value):

        if value is None:
            return value

        value = str(value).strip().upper()

        if value not in VALID_HARVEST_UNITS:
            raise ValueError("Invalid harvest unit")

        return value

    @field_validator("quality_grade", mode="before")
    @classmethod
    def validate_quality_grade(cls, value):

        if value is None:
            return value

        value = str(value).strip().upper()

        if value not in VALID_QUALITY_GRADES:
            raise ValueError("Invalid quality grade")

        return value


class HarvestStatusUpdate(BaseModel):

    status: str

    rejection_reason: Optional[str] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):

        value = value.strip().upper()

        if value not in VALID_HARVEST_STATUSES:
            raise ValueError("Invalid harvest status")

        return value

    @model_validator(mode="after")
    def validate_rejection_reason(self):

        if (
            self.status == "REJECTED"
            and (
                not self.rejection_reason
                or not self.rejection_reason.strip()
            )
        ):
            raise ValueError(
                "Rejection reason is required"
            )

        return self


class HarvestResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    harvest_code: str

    cultivation_id: int

    harvest_date: date

    harvested_quantity: Decimal
    marketable_quantity: Decimal
    damaged_quantity: Decimal
    rejected_quantity: Decimal

    unit: str

    quality_grade: str

    moisture_percentage: Optional[Decimal]

    storage_type: Optional[str]
    storage_location: Optional[str]
    storage_remarks: Optional[str]

    remarks: Optional[str]

    status: str
    rejection_reason: Optional[str]

    created_by: Optional[int]
    updated_by: Optional[int]
    approved_by: Optional[int]

    approved_at: Optional[datetime]

    created_at: datetime
    updated_at: datetime


class HarvestSummaryResponse(BaseModel):

    cultivation_id: int

    total_harvest_records: int

    total_harvested_quantity: Decimal
    total_marketable_quantity: Decimal
    total_damaged_quantity: Decimal
    total_rejected_quantity: Decimal

    unit: str
