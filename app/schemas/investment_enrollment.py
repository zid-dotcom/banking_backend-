from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.savings_cash_workflow import (
    SavingsCashActorOut,
    SavingsCashReviewOut,
)


InvestmentPaymentFrequency = Literal["daily", "weekly", "monthly"]
InvestmentEnrollmentStatus = Literal["pending", "approved", "rejected"]
InvestmentEnrollmentWorkflowStage = Literal[
    "cashier_pending",
    "accountant_pending",
    "manager_pending",
    "online_accountant_pending",
    "online_accountant_forward_manager",
    "district_accountant_pending",
    "online_accountant_after_district",
    "approved",
    "rejected",
]


class InvestmentEnrollmentCreate(BaseModel):
    member_code: str = Field(min_length=1, max_length=40)
    scheme_code: str = Field(min_length=1, max_length=20)
    payment_frequency: InvestmentPaymentFrequency
    payment_method: Literal["cash", "online"] = "cash"
    payment_transaction_id: str | None = Field(default=None, min_length=3, max_length=120)


class InvestmentEnrollmentPaymentOut(BaseModel):
    installment_number: int
    amount: Decimal
    paid_at: datetime
    received_by: SavingsCashActorOut


class InvestmentEnrollmentOut(BaseModel):
    application_code: str
    account_number: str | None = None
    member_code: str
    member_name: str
    scheme_code: str
    scheme_name: str
    scheme_description: str | None = None
    daily_amount: Decimal
    weekly_amount: Decimal
    monthly_amount: Decimal
    term_months: int
    annual_interest_rate: Decimal
    interest_method: str
    early_withdrawal_allowed: bool
    early_withdrawal_penalty_percent: Decimal
    payment_frequency: InvestmentPaymentFrequency
    installment_amount: Decimal
    installments_paid: int
    total_amount_paid: Decimal
    payments: list[InvestmentEnrollmentPaymentOut] = Field(default_factory=list)
    payment_method: Literal["cash", "online"]
    payment_transaction_id: str | None = None
    payment_proof_url: str | None = None
    branch_code: str
    branch_name: str
    application_status: InvestmentEnrollmentStatus
    workflow_stage: InvestmentEnrollmentWorkflowStage
    submitted_by: SavingsCashActorOut
    workflow_audit: list[SavingsCashReviewOut]
    created_at: datetime


class InvestmentEnrollmentCashierDecision(BaseModel):
    status: Literal["received", "not_received"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_cash_not_received(self) -> "InvestmentEnrollmentCashierDecision":
        if self.status == "not_received" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when cash was not received")
        return self


class InvestmentEnrollmentAccountantDecision(BaseModel):
    status: Literal["approved", "not_approved"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_not_approved(self) -> "InvestmentEnrollmentAccountantDecision":
        if self.status == "not_approved" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when cash is not approved")
        return self


class InvestmentEnrollmentManagerDecision(BaseModel):
    status: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_rejected(self) -> "InvestmentEnrollmentManagerDecision":
        if self.status == "rejected" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when rejecting an enrollment")
        return self


class InvestmentEnrollmentOnlinePaymentDecision(BaseModel):
    status: Literal["credited", "not_credited"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_not_credited(self) -> "InvestmentEnrollmentOnlinePaymentDecision":
        if self.status == "not_credited" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when payment is not credited")
        return self
