from datetime import datetime
from datetime import date
from decimal import Decimal
from typing import Literal, Self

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


class MemberPasswordResetCodeOut(BaseModel):
    member_code: str
    reset_code: str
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


class MemberPasswordReset(BaseModel):
    member_code: str = Field(min_length=1, max_length=40)
    reset_code: str = Field(min_length=16, max_length=100)
    password: str = Field(min_length=8, max_length=72)
    confirm_password: str = Field(min_length=8, max_length=72)

    @field_validator("member_code")
    @classmethod
    def normalize_member_code(cls, value: str) -> str:
        normalized = value.strip().upper()
        if not normalized:
            raise ValueError("Member code cannot be blank")
        return normalized

    @field_validator("reset_code")
    @classmethod
    def normalize_reset_code(cls, value: str) -> str:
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


class MemberPasswordResetOut(BaseModel):
    message: str
    member_code: str


class MemberCurrentStatusOut(BaseModel):
    member_code: str
    full_name: str
    phone: str
    application_status: str
    payment_status: str
    approved_at: datetime | None


class MemberSavingsTransactionOut(BaseModel):
    transaction_type: str
    amount: Decimal
    balance_after: Decimal
    created_at: datetime
    related_application_code: str | None = None
    related_account_number: str | None = None


class MemberSavingsAccountDetailsOut(BaseModel):
    application_code: str
    scheme_code: str
    scheme_name: str
    scheme_description: str | None = None
    account_number: str
    opening_deposit: Decimal
    account_balance: Decimal
    application_status: str
    opened_at: datetime
    application_created_at: datetime
    nominee_name: str
    nominee_relationship: str
    nominee_date_of_birth: date
    nominee_aadhaar_last4: str | None = None
    payment_method: str | None = None
    payment_transaction_id: str | None = None
    payment_proof_url: str | None = None
    branch_code: str
    branch_name: str
    transactions: list[MemberSavingsTransactionOut] = Field(default_factory=list)


class MemberFixedDepositAccountDetailsOut(BaseModel):
    application_code: str
    account_number: str
    scheme_code: str
    scheme_name: str
    scheme_description: str | None = None
    principal_amount: Decimal
    term_months: int
    annual_interest_rate: Decimal
    interest_method: str
    interest_payout_frequency: str
    early_withdrawal_allowed: bool
    early_withdrawal_penalty_percent: Decimal
    auto_renewal_requested: bool
    auto_renewal_allowed: bool
    loan_against_deposit_allowed: bool
    application_status: str
    payment_status: Literal["completed", "debited_and_credited"]
    opened_at: datetime
    application_created_at: datetime
    payment_method: str | None = None
    payment_transaction_id: str | None = None
    payment_proof_url: str | None = None
    source_savings_account_number: str | None = None
    nominee_name: str | None = None
    nominee_relationship: str | None = None
    nominee_date_of_birth: date | None = None
    nominee_aadhaar_last4: str | None = None
    nominee_aadhaar_front_url: str | None = None
    nominee_aadhaar_back_url: str | None = None
    nominee_pan_last4: str | None = None
    branch_code: str
    branch_name: str


class MemberShareDetailsOut(BaseModel):
    share_number: str
    source_type: str
    number_of_shares: int
    share_amount: Decimal
    total_amount: Decimal
    payment_method: str
    transaction_id: str | None = None
    payment_proof_url: str | None = None
    status: str
    referral_code: str | None = None
    submitted_at: datetime | None = None
    cashier_reviewed_at: datetime | None = None
    cash_credited_at: datetime | None = None
    branch_accountant_verified_at: datetime | None = None
    district_accountant_verified_at: datetime | None = None
    district_credited_at: datetime | None = None
    approved_at: datetime | None = None
    rejected_at: datetime | None = None
    rejection_reason: str | None = None


class MemberSharesOut(BaseModel):
    approved_share_count: int
    approved_share_amount: Decimal
    shares: list[MemberShareDetailsOut] = Field(default_factory=list)


class MemberProfileOut(MemberCurrentStatusOut):
    application_code: str
    date_of_birth: date | None = None
    email: str | None = None
    address: str
    referral_code: str | None = None
    aadhaar_number: str
    aadhaar_last4: str
    pan_number: str | None = None
    pan_last4: str | None = None
    aadhaar_front_url: str
    aadhaar_back_url: str
    member_photo_url: str | None = None
    member_signature_url: str | None = None
    nominee_name: str | None = None
    nominee_relationship: str | None = None
    nominee_phone: str | None = None
    nominee_date_of_birth: date | None = None
    nominee_aadhaar_number: str | None = None
    nominee_aadhaar_last4: str | None = None
    nominee_pan_number: str | None = None
    nominee_aadhaar_front_url: str | None = None
    nominee_aadhaar_back_url: str | None = None
    nominee_pan_last4: str | None = None
    payment_method: str
    payment_transaction_id: str | None = None
    payment_screenshot_url: str | None = None
    membership_fee: Decimal
    created_at: datetime


class MemberLoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    member: MemberCurrentStatusOut
