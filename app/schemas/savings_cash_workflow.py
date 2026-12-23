from datetime import datetime
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.schemas.account_application import AccountApplicationOut
from app.schemas.fixed_deposit_savings_transfer import (
    FixedDepositSavingsTransferEntryOut,
)


CashWorkflowApplicationType = Literal[
    "member_registration",
    "savings",
    "shares",
    "investment",
    "fixed_deposit",
]

DistrictWorkflowApplicationType = Literal[
    "member_registration",
    "savings",
    "shares",
    "investment",
    "fixed_deposit",
]


class SavingsCashReviewDecision(BaseModel):
    status: Literal["received", "not_received"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_cash_not_received(self) -> Self:
        if self.status == "not_received" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when cash was not received")
        return self


class SavingsCashAccountantDecision(BaseModel):
    status: Literal["approved", "not_approved"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_not_approved(self) -> Self:
        if self.status == "not_approved" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when cash is not approved")
        return self


class SavingsCashManagerDecision(BaseModel):
    status: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_rejection_note(self) -> Self:
        if self.status == "rejected" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when rejecting the application")
        return self


class SavingsOnlinePaymentDecision(BaseModel):
    status: Literal["credited", "not_credited"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_not_credited(self) -> Self:
        if self.status == "not_credited" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when the payment is not credited")
        return self


class SavingsCashActorOut(BaseModel):
    user_id: int
    name: str
    username: str
    staff_code: str
    role: str
    role_code: str


class SavingsCashReviewOut(BaseModel):
    stage: str
    decision: str
    reviewed_by: SavingsCashActorOut
    reviewed_at: datetime
    note: str | None


class SavingsCashApplicationOut(AccountApplicationOut):
    account_type: Literal["savings"] = "savings"
    workflow_stage: Literal[
        "cashier_pending",
        "accountant_pending",
        "online_accountant_pending",
        "online_accountant_forward_manager",
        "district_accountant_pending",
        "online_accountant_after_district",
        "online_manager_pending",
        "manager_pending",
        "approved",
        "rejected",
    ]
    workflow_audit: list[SavingsCashReviewOut] = Field(default_factory=list)
    payment_status: str
    account_credit_status: Literal["credited", "not_credited"]
    account_number: str | None = None
    account_balance: Decimal | None = None
    credited_amount: Decimal | None = None


class CashWorkflowHistoryOut(BaseModel):
    application_type: CashWorkflowApplicationType
    application_code: str
    branch_code: str
    branch_name: str
    activity_at: datetime
    member_code: str | None
    member_name: str
    payment_method: str
    amount: Decimal
    amount_type: Literal[
        "membership_fee",
        "opening_deposit",
        "share_purchase",
        "investment_installment",
        "fixed_deposit",
    ]
    payment_status: str | None
    application_status: str
    workflow_stage: str
    submitted_by: SavingsCashActorOut | None
    workflow_audit: list[SavingsCashReviewOut] = Field(default_factory=list)
    account_number: str | None = None
    source_savings_account_number: str | None = None
    account_balance: Decimal | None = None
    credited_amount: Decimal | None = None
    account_credit_status: Literal["credited", "not_credited"] | None = None
    fixed_deposit_savings_transfer_entries: list[
        FixedDepositSavingsTransferEntryOut
    ] = Field(default_factory=list)
    scheme_code: str | None = None
    scheme_name: str | None = None
    payment_frequency: Literal["daily", "weekly", "monthly"] | None = None
    interest_payout_frequency: str | None = None
    auto_renewal_requested: bool | None = None
    created_at: datetime
