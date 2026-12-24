
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


class CultivationInputCreate(BaseModel):

    cultivation_id: int = Field(gt=0)
    input_id: int = Field(gt=0)

    quantity: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=3,
    )

    unit: str = Field(min_length=1, max_length=30)

    unit_price: Decimal = Field(
        ge=0,
        max_digits=14,
        decimal_places=2,
    )

    purchase_date: Optional[date] = None

    supplier_name: Optional[str] = Field(
        default=None,
        max_length=200,
    )

    bill_number: Optional[str] = Field(
        default=None,
        max_length=100,
    )

    remarks: Optional[str] = None

    @field_validator("unit", mode="before")
    @classmethod
    def validate_unit(cls, value):
        return str(value).strip().upper()


class CultivationInputUpdate(BaseModel):

    quantity: Optional[Decimal] = Field(
        default=None,
        gt=0,
        max_digits=14,
        decimal_places=3,
    )

    unit: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=30,
    )

    unit_price: Optional[Decimal] = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=2,
    )

    purchase_date: Optional[date] = None

    supplier_name: Optional[str] = Field(
        default=None,
        max_length=200,
    )

    bill_number: Optional[str] = Field(
        default=None,
        max_length=100,
    )

    remarks: Optional[str] = None

    @field_validator("unit", mode="before")
    @classmethod
    def validate_unit(cls, value):
        if value is None:
            return value
        return str(value).strip().upper()


class CultivationInputStatusUpdate(BaseModel):

    status: str

    rejection_reason: Optional[str] = None

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        value = value.strip().upper()

        if value not in {"APPROVED", "REJECTED"}:
            raise ValueError(
                "Status must be APPROVED or REJECTED"
            )

        return value


class CultivationInputResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    cultivation_id: int
    input_id: int

    quantity: Decimal
    unit: str
    unit_price: Decimal
    total_amount: Decimal

    purchase_date: Optional[date]
    supplier_name: Optional[str]
    bill_number: Optional[str]

    status: str
    remarks: Optional[str]
    rejection_reason: Optional[str]

    created_by: Optional[int]
    updated_by: Optional[int]
    approved_by: Optional[int]
    approved_at: Optional[datetime]

    created_at: datetime
    updated_at: datetime
