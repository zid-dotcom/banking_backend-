from datetime import datetime
from datetime import date
from decimal import Decimal
from typing import Self

from pydantic import BaseModel, Field, field_validator, model_validator


class MemberActivationCodeRequest(BaseModel):
    member_code: str = Field(min_length=1, max_length=40)

    @field_validator("member_code")
    @classmethod
    def normalize_member_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Member code cannot be blank")
        return normalized


class MemberActivationCodeOut(BaseModel):
    member_code: str
    activation_code: str
    expires_at: datetime


class MemberPasswordSetup(BaseModel):
    member_code: str = Field(min_length=1, max_length=40)
    activation_code: str = Field(min_length=16, max_length=100)
    password: str = Field(min_length=8, max_length=72)
    confirm_password: str = Field(min_length=8, max_length=72)

    @field_validator("member_code")
    @classmethod
    def normalize_member_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Member code cannot be blank")
        return normalized

    @field_validator("activation_code")
    @classmethod
    def normalize_activation_code(cls, value: str) -> str:
        return value.strip()

    @field_validator("password", "confirm_password")
    @classmethod
    def validate_password_byte_length(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password cannot exceed 72 UTF-8 bytes")
        return value

    @model_validator(mode="after")
    def passwords_match(self) -> Self:
        if self.password != self.confirm_password:
            raise ValueError("Password and confirm_password must match")
        return self


class MemberLoginRequest(BaseModel):
    member_code: str = Field(min_length=1, max_length=40)
    password: str = Field(min_length=1, max_length=72)

    @field_validator("member_code")
    @classmethod
    def normalize_member_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Member code cannot be blank")
        return normalized

    @field_validator("password")
    @classmethod
    def validate_password_byte_length(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password cannot exceed 72 UTF-8 bytes")
        return value


class MemberPasswordSetupOut(BaseModel):
    message: str
    member_code: str


class MemberCurrentStatusOut(BaseModel):
    member_code: str
    full_name: str
    phone: str
    application_status: str
    payment_status: str
    approved_at: datetime | None


class MemberShareOut(BaseModel):
    share_number: str
    source_type: str
    number_of_shares: int
    share_amount: Decimal
    total_amount: Decimal
    payment_method: str
    transaction_id: str | None = None
    approved_at: datetime | None = None


class MemberSavingsAccountOut(BaseModel):
    application_code: str
    scheme_code: str
    scheme_name: str
    account_number: str
    opening_deposit: Decimal
    account_balance: Decimal
    application_status: str
    opened_at: datetime


class MemberProfileOut(MemberCurrentStatusOut):
    application_code: str
    date_of_birth: date | None = None
    email: str | None = None
    address: str
    referral_code: str | None = None
    aadhaar_number: str
    aadhaar_last4: str
    pan_last4: str | None = None
    aadhaar_front_url: str
    aadhaar_back_url: str
    nominee_name: str | None = None
    nominee_relationship: str | None = None
    nominee_phone: str | None = None
    payment_method: str
    payment_transaction_id: str | None = None
    payment_screenshot_url: str | None = None
    membership_fee: Decimal
    total_shares: int = Field(
        description="Count of approved registration and purchased shares."
    )
    total_share_amount: Decimal = Field(
        description="Combined value of approved registration and purchased shares."
    )
    shares: list[MemberShareOut] = Field(default_factory=list)
    total_savings_balance: Decimal = Field(
        description="Combined current balance of opened Savings accounts."
    )
    savings_accounts: list[MemberSavingsAccountOut] = Field(default_factory=list)
    created_at: datetime


class MemberLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    member: MemberCurrentStatusOut
