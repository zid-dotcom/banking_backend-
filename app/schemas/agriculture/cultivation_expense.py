
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


VALID_EXPENSE_TYPES = {
    "LABOUR",
    "IRRIGATION",
    "MACHINERY",
    "TRANSPORT",
    "ELECTRICITY",
    "RENT",
    "OTHER",
}

VALID_PAYMENT_METHODS = {
    "CASH",
    "BANK",
    "UPI",
}

VALID_EXPENSE_STATUSES = {
    "PENDING",
    "APPROVED",
    "REJECTED",
}


class CultivationExpenseCreate(BaseModel):

    cultivation_id: int = Field(gt=0)

    expense_type: str = Field(
        min_length=2,
        max_length=30,
    )

    expense_date: date

    description: str = Field(
        min_length=2,
    )

    quantity: Optional[Decimal] = Field(
        default=None,
        gt=0,
        max_digits=14,
        decimal_places=3,
    )

    unit: Optional[str] = Field(
        default=None,
        max_length=30,
    )

    amount: Decimal = Field(
        gt=0,
        max_digits=14,
        decimal_places=2,
    )

    payment_method: str = "CASH"

    reference_number: Optional[str] = Field(
        default=None,
        max_length=100,
    )

    remarks: Optional[str] = None

    @field_validator("expense_type", mode="before")
    @classmethod
    def validate_expense_type(cls, value):
        value = str(value).strip().upper()

        if value not in VALID_EXPENSE_TYPES:
            raise ValueError("Invalid expense type")

        return value

    @field_validator("payment_method", mode="before")
    @classmethod
    def validate_payment_method(cls, value):
        value = str(value).strip().upper()

        if value not in VALID_PAYMENT_METHODS:
            raise ValueError("Invalid payment method")

        return value


class CultivationExpenseUpdate(BaseModel):

    expense_type: Optional[str] = None
    expense_date: Optional[date] = None
    description: Optional[str] = None

    quantity: Optional[Decimal] = Field(
        default=None,
        gt=0,
        max_digits=14,
        decimal_places=3,
    )

    unit: Optional[str] = None

    amount: Optional[Decimal] = Field(
        default=None,
        gt=0,
        max_digits=14,
        decimal_places=2,
    )

    payment_method: Optional[str] = None
    reference_number: Optional[str] = None
    remarks: Optional[str] = None

    @field_validator("expense_type", mode="before")
    @classmethod
    def validate_expense_type(cls, value):
        if value is None:
            return value

        value = str(value).strip().upper()

        if value not in VALID_EXPENSE_TYPES:
            raise ValueError("Invalid expense type")

        return value

    @field_validator("payment_method", mode="before")
    @classmethod
    def validate_payment_method(cls, value):
        if value is None:
            return value

        value = str(value).strip().upper()

        if value not in VALID_PAYMENT_METHODS:
            raise ValueError("Invalid payment method")

        return value


class CultivationExpenseStatusUpdate(BaseModel):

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


class CultivationExpenseResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    cultivation_id: int

    expense_type: str
    expense_date: date
    description: str

    quantity: Optional[Decimal]
    unit: Optional[str]

    amount: Decimal

    payment_method: str
    reference_number: Optional[str]

    status: str
    remarks: Optional[str]
    rejection_reason: Optional[str]

    created_by: Optional[int]
    updated_by: Optional[int]
    approved_by: Optional[int]
    approved_at: Optional[datetime]

    created_at: datetime
    updated_at: datetime
