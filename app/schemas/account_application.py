from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AccountApplicationCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    member_code: str = Field(min_length=1, max_length=40)
    scheme_code: str = Field(min_length=1, max_length=20)
    deposit_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    payment_method: Literal["online", "cash"]
    payment_transaction_id: str | None = Field(default=None, min_length=3, max_length=120)
    nominee_name: str = Field(min_length=2, max_length=150)
    nominee_relationship: str = Field(min_length=2, max_length=60)
    nominee_date_of_birth: date
    nominee_aadhaar_number: str | None = Field(default=None, pattern=r"^\d{12}$")

    @field_validator("member_code", "scheme_code")
    @classmethod
    def normalize_codes(cls, value: str) -> str:
        return value.upper()

    @field_validator("payment_transaction_id", "nominee_aadhaar_number", mode="before")
    @classmethod
    def blank_optional_fields_to_none(cls, value: str | None) -> str | None:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("nominee_date_of_birth")
    @classmethod
    def validate_nominee_date_of_birth(cls, value: date) -> date:
        today = date.today()
        if value > today:
            raise ValueError("Nominee date of birth cannot be in the future")
        age = today.year - value.year - ((today.month, today.day) < (value.month, value.day))
        if age < 18:
            raise ValueError("Nominee must be at least 18 years old")
        return value


class AccountApplicationSubmitterOut(BaseModel):
    name: str
    role: str
    role_code: str
    staff_code: str


class AccountApplicationOut(BaseModel):
    application_code: str
    account_type: Literal["savings", "fixed_deposit"]
    member_code: str
    member_name: str
    scheme_code: str
    scheme_name: str
    deposit_amount: Decimal
    payment_method: Literal["online", "cash"] | None
    payment_transaction_id: str | None
    payment_screenshot_attached: bool
    payment_screenshot_url: str | None = None
    nominee_name: str
    nominee_relationship: str
    nominee_date_of_birth: date
    nominee_aadhaar_last4: str | None
    submitted_by: AccountApplicationSubmitterOut
    application_status: Literal["pending", "approved", "rejected"]
    created_at: datetime
