from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


OnlineTransactionType = Literal[
    "member_registration",
    "savings_opening",
    "share_purchase",
    "investment_enrollment",
    "fixed_deposit",
]
OnlineCreditStatus = Literal["pending", "credited", "not_credited"]
OnlineManagerDecision = Literal["pending", "approved", "rejected"]


class OnlineTransactionReviewOut(BaseModel):
    stage: str
    decision: str
    reviewed_at: datetime
    reviewed_by_name: str
    note: str | None = None


class BranchAccountantOnlineTransactionOut(BaseModel):
    transaction_type: OnlineTransactionType
    application_code: str
    member_code: str | None
    member_name: str
    member_phone: str
    amount: Decimal
    payment_method: str | None = None
    payment_transaction_id: str | None
    payment_status: str
    application_status: str
    credit_status: OnlineCreditStatus
    branch_accountant_decision: str | None = None
    branch_accountant_decided_at: datetime | None = None
    district_accountant_decision: str | None = None
    district_accountant_decided_at: datetime | None = None
    manager_decision: OnlineManagerDecision
    manager_decided_at: datetime | None = None
    submitted_at: datetime
    payment_proof_url: str | None = None
    scheme_code: str | None = None
    scheme_name: str | None = None
    account_number: str | None = None
    membership_fee: Decimal | None = None
    registration_share_amount: Decimal | None = None
    share_number: str | None = None
    number_of_shares: int | None = None
    workflow_audit: list[OnlineTransactionReviewOut] = Field(default_factory=list)


class OnlineTransactionTypeSummaryOut(BaseModel):
    transaction_type: OnlineTransactionType
    transaction_count: int
    submitted_amount: Decimal
    credited_count: int
    credited_amount: Decimal
    pending_count: int
    not_credited_count: int


class BranchAccountantOnlineTransactionReportOut(BaseModel):
    from_date: date | None = None
    to_date: date | None = None
    all_dates: bool = False
    total_transactions: int
    total_submitted_amount: Decimal
    total_credited_count: int
    total_credited_amount: Decimal
    total_pending_count: int
    total_not_credited_count: int
    transactions_by_type: list[OnlineTransactionTypeSummaryOut]
    items: list[BranchAccountantOnlineTransactionOut]
    limit: int
    offset: int
