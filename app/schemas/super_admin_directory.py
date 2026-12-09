from datetime import datetime
from decimal import Decimal
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

from app.schemas.member_registration import ApprovedMemberOut, RegisteredByOut

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class SuperAdminApprovedMemberSummaryOut(BaseModel):
    application_code: str
    member_code: str | None
    full_name: str
    phone: str
    branch_code: str
    branch_name: str
    registered_by: RegisteredByOut | None = None
    referral_code: str | None = Field(
        default=None,
        description="Current staff referral code attributed to this member.",
    )
    referral_person_name: str | None = None
    payment_method: str
    payment_status: str
    application_status: str
    approved_at: datetime | None
    created_at: datetime


class SuperAdminApprovedMemberReferralUpdate(BaseModel):
    referral_code: str | None = Field(
        ...,
        min_length=4,
        max_length=20,
        pattern=r"^[A-Za-z0-9-]+$",
        description="Set a staff referral code, or null to remove the attribution.",
    )


class SuperAdminApprovedMemberReferralOut(BaseModel):
    member_code: str
    member_name: str
    referral_code: str | None
    referral_person_name: str | None


class SuperAdminApprovedSavingsOut(BaseModel):
    application_code: str
    member_code: str | None
    member_name: str
    branch_code: str
    branch_name: str
    scheme_code: str
    scheme_name: str
    deposit_amount: Decimal
    payment_method: str | None = None
    payment_transaction_id: str | None = None
    application_status: str
    account_number: str | None = None
    account_balance: Decimal | None = None
    opened_at: datetime | None = None
    created_at: datetime


class SuperAdminApprovedShareOut(BaseModel):
    share_number: str
    source_type: str
    member_code: str | None
    member_name: str
    branch_code: str
    branch_name: str
    number_of_shares: int
    share_amount: Decimal
    total_amount: Decimal
    payment_method: str
    transaction_id: str | None = None
    approved_at: datetime | None = None
    submitted_at: datetime | None = None


class SuperAdminApprovedMemberDetailOut(ApprovedMemberOut):
    aadhaar_number: str
    pan_last4: str | None = None
    total_shares: int = Field(
        description="Total count of this member's approved shares."
    )
    total_share_amount: Decimal = Field(
        description="Combined value of this member's approved shares."
    )
    shares: list[SuperAdminApprovedShareOut] = Field(default_factory=list)
    total_savings_balance: Decimal = Field(
        description="Combined current balance of this member's opened Savings accounts."
    )
    savings_accounts: list[SuperAdminApprovedSavingsOut] = Field(
        default_factory=list
    )
