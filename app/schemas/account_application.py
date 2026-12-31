from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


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


class FixedDepositApplicationCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    member_code: str = Field(min_length=1, max_length=40)
    scheme_code: str = Field(min_length=1, max_length=20)
    deposit_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    payment_method: Literal["online", "cash", "savings_transfer", "cheque"]
    payment_transaction_id: str | None = Field(default=None, min_length=3, max_length=120)
    savings_account_number: str | None = Field(default=None, max_length=16)
    auto_renewal_requested: bool = False
    nominee_source: Literal["existing", "new"] | None = None
    nominee_name: str | None = Field(default=None, min_length=2, max_length=150)
    nominee_relationship: str | None = Field(default=None, min_length=2, max_length=60)
    nominee_date_of_birth: date | None = None
    nominee_aadhaar_number: str | None = Field(default=None, pattern=r"^\d{12}$")
    nominee_pan_number: str | None = Field(
        default=None,
        pattern=r"^[A-Z]{5}[0-9]{4}[A-Z]$",
    )

    @field_validator("member_code", "scheme_code")
    @classmethod
    def normalize_codes(cls, value: str) -> str:
        return value.upper()

    @field_validator(
        "payment_transaction_id",
        "savings_account_number",
        "nominee_aadhaar_number",
        "nominee_pan_number",
        mode="before",
    )
    @classmethod
    def blank_optional_fields_to_none(cls, value: str | None) -> str | None:
        if not isinstance(value, str) or not value.strip():
            return None
        return value.strip().upper()

    @field_validator("nominee_name", "nominee_relationship", mode="before")
    @classmethod
    def normalize_optional_nominee_text(cls, value: str | None) -> str | None:
        return value.strip() or None if isinstance(value, str) else value

    @field_validator("nominee_source", mode="before")
    @classmethod
    def blank_nominee_source_to_none(cls, value: str | None) -> str | None:
        return value.strip().lower() or None if isinstance(value, str) else value

    @field_validator("nominee_date_of_birth")
    @classmethod
    def validate_nominee_date_of_birth(cls, value: date | None) -> date | None:
        if value is not None and value > date.today():
            raise ValueError("Nominee date of birth cannot be in the future")
        return value

    @model_validator(mode="after")
    def validate_new_nominee_fields(self) -> "FixedDepositApplicationCreate":
        if self.payment_method == "savings_transfer":
            if not self.savings_account_number:
                raise ValueError(
                    "Savings account number is required for a Savings-to-FD transfer"
                )
            if self.payment_transaction_id:
                raise ValueError(
                    "Transaction ID is not used for a Savings-to-FD transfer"
                )
        elif self.savings_account_number:
            raise ValueError(
                "Savings account number is only accepted for a Savings-to-FD transfer"
            )
        if self.nominee_source == "new":
            required_fields = {
                "nominee_name": self.nominee_name,
                "nominee_relationship": self.nominee_relationship,
                "nominee_date_of_birth": self.nominee_date_of_birth,
                "nominee_aadhaar_number": self.nominee_aadhaar_number,
            }
            missing = [field for field, value in required_fields.items() if value is None]
            if missing:
                raise ValueError(
                    "New nominee requires name, relationship, date of birth, and Aadhaar number"
                )
        return self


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
    payment_method: Literal["online", "cash", "savings_transfer", "cheque"] | None
    payment_transaction_id: str | None
    savings_account_number: str | None = None
    payment_screenshot_attached: bool
    payment_screenshot_url: str | None = None
    nominee_name: str | None
    nominee_relationship: str | None
    nominee_date_of_birth: date | None
    nominee_aadhaar_last4: str | None
    nominee_aadhaar_front_url: str | None = None
    nominee_aadhaar_back_url: str | None = None
    nominee_pan_last4: str | None = None
    interest_payout_frequency: str | None = None
    auto_renewal_requested: bool | None = None
    submitted_by: AccountApplicationSubmitterOut
    application_status: Literal["pending", "approved", "rejected"]
    created_at: datetime


class FixedDepositMemberNomineeOut(BaseModel):
    member_code: str
    nominee_available: bool
    nominee_name: str | None = None
    nominee_relationship: str | None = None
    nominee_date_of_birth: date | None = None
    nominee_aadhaar_last4: str | None = None
    nominee_aadhaar_front_url: str | None = None
    nominee_aadhaar_back_url: str | None = None
    nominee_pan_last4: str | None = None
