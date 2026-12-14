from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator


CashDayStatus = Literal[
    "holiday",
    "awaiting_cashier",
    "open",
    "awaiting_accountant",
    "approved",
]


class BranchCashDayOpeningCreate(BaseModel):
    business_date: date | None = None
    opening_amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class BranchCashDayOpeningUpdate(BaseModel):
    opening_amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)


class BranchCashDayHolidayCreate(BaseModel):
    business_date: date
    reason: str = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def normalize_reason(self) -> Self:
        self.reason = self.reason.strip()
        if not self.reason:
            raise ValueError("A holiday reason is required")
        return self


class BranchCashDayOpeningDecision(BaseModel):
    decision: Literal["accepted", "rejected"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_rejection_note(self) -> Self:
        if self.decision == "rejected" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when rejecting opening cash")
        return self


class BranchCashTransactionCreate(BaseModel):
    investment_application_code: str = Field(min_length=1, max_length=50)
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    reference: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def trim_optional_fields(self) -> Self:
        if self.reference is not None:
            self.reference = self.reference.strip() or None
        if self.note is not None:
            self.note = self.note.strip() or None
        return self


class BranchCashTransactionBulkCreate(BaseModel):
    transactions: list[BranchCashTransactionCreate] = Field(min_length=1, max_length=100)


class BranchCashTransactionDecision(BaseModel):
    decision: Literal["verified", "rejected"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_rejection_note(self) -> Self:
        if self.decision == "rejected" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when rejecting a transaction")
        return self


class BranchCashDayClosingCreate(BaseModel):
    closing_amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    note: str | None = Field(default=None, max_length=1000)


class BranchCashDayClosingDecision(BaseModel):
    decision: Literal["approved", "needs_correction"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_correction_note(self) -> Self:
        if self.decision == "needs_correction" and not (
            self.note and self.note.strip()
        ):
            raise ValueError("A note is required when requesting a correction")
        return self


class BranchCashDayAuditOut(BaseModel):
    event_type: str
    actor_user_id: int
    actor_name: str
    actor_role: str
    occurred_at: datetime
    transaction_id: int | None = None
    note: str | None = None


class BranchCashTransactionOut(BaseModel):
    id: int
    transaction_code: str
    investment_application_code: str
    member_code: str
    member_name: str
    scheme_code: str
    scheme_name: str
    transaction_type: Literal["investment_payment"]
    amount: Decimal
    source_type: Literal["cashier", "collection_agent"]
    status: Literal["pending_cashier", "verified", "rejected"]
    reference: str | None = None
    note: str | None = None
    submitted_by_user_id: int
    submitted_by_name: str
    submitted_at: datetime
    reviewed_by_user_id: int | None = None
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None


class BranchCashDayOut(BaseModel):
    id: int
    branch_code: str
    branch_name: str
    business_date: date
    status: CashDayStatus
    opening_amount: Decimal | None = None
    opening_submitted_by_user_id: int | None = None
    opening_submitted_at: datetime | None = None
    opening_accepted_by_user_id: int | None = None
    opening_accepted_at: datetime | None = None
    total_investment_collections: Decimal
    expected_closing_amount: Decimal | None = None
    closing_amount: Decimal | None = None
    closing_difference: Decimal | None = None
    closing_submitted_by_user_id: int | None = None
    closing_submitted_at: datetime | None = None
    closing_approved_by_user_id: int | None = None
    closing_approved_at: datetime | None = None
    holiday_reason: str | None = None
    transactions: list[BranchCashTransactionOut] = Field(default_factory=list)
    workflow_audit: list[BranchCashDayAuditOut] = Field(default_factory=list)
    created_at: datetime


class BranchCashDayListOut(BaseModel):
    items: list[BranchCashDayOut]
    total: int
    limit: int
    offset: int
