from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.schemas.branch_accountant_online_transaction_report import (
    OnlineTransactionType,
)
from app.schemas.branch_bank_balance import (
    BranchBankCreditOut,
    BranchBankOutflowOut,
    BranchBankTransactionOut,
)
from app.schemas.fixed_deposit_savings_transfer import (
    FixedDepositSavingsTransferEntryOut,
)


CashDayStatus = Literal[
    "holiday",
    "awaiting_cashier",
    "open",
    "awaiting_accountant",
    "approved",
]
AccountantApprovalStatus = Literal[
    "not_applicable",
    "not_submitted",
    "pending",
    "returned_for_correction",
    "approved",
]
BranchCashTransactionType = Literal[
    "investment_payment",
    "investment_enrollment_payment",
    "deposit",
    "withdrawal",
    "member_registration_payment",
    "share_purchase_payment",
    "savings_opening_payment",
    "fixed_deposit_payment",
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


class BranchCashDayAdditionalOpeningCreate(BaseModel):
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def normalize_note(self) -> Self:
        if self.note is not None:
            self.note = self.note.strip() or None
        return self


class BranchCashDayAdditionalOpeningDecision(BaseModel):
    decision: Literal["accepted", "rejected"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def normalize_decision_note(self) -> Self:
        if self.note is not None:
            self.note = self.note.strip() or None
        if self.decision == "rejected" and not self.note:
            raise ValueError("A note is required when rejecting an additional opening")
        return self


class BranchCashDayAdditionalOpeningOut(BaseModel):
    id: int
    cash_day_id: int
    business_date: date
    amount: Decimal
    status: Literal["awaiting_cashier", "accepted", "rejected"]
    submitted_by_user_id: int
    submitted_by_name: str
    submitted_at: datetime
    reviewed_by_user_id: int | None = None
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    note: str | None = None
    review_note: str | None = None
    bank_balance_after: Decimal | None = None


class BranchCashDayOpeningAllocationOut(BaseModel):
    allocation_type: Literal["initial", "additional"]
    allocation_id: int
    amount: Decimal
    status: Literal["awaiting_cashier", "accepted", "rejected"]
    submitted_by_user_id: int | None = None
    submitted_by_name: str | None = None
    submitted_at: datetime | None = None
    accepted_by_user_id: int | None = None
    accepted_by_name: str | None = None
    accepted_at: datetime | None = None
    note: str | None = None
    review_note: str | None = None
    bank_balance_after: Decimal | None = None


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


class BranchCashSavingsTransactionCreate(BaseModel):
    savings_account_number: str = Field(min_length=1, max_length=16)
    transaction_type: Literal["deposit", "withdrawal"]
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    reference: str | None = Field(default=None, max_length=120)
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def trim_optional_fields(self) -> Self:
        if self.savings_account_number:
            self.savings_account_number = self.savings_account_number.strip()
        if not self.savings_account_number:
            raise ValueError("A Savings account number is required")
        if self.reference is not None:
            self.reference = self.reference.strip() or None
        if self.note is not None:
            self.note = self.note.strip() or None
        return self


class CashierSavingsAccountLookupOut(BaseModel):
    savings_account_number: str
    member_code: str
    member_name: str
    member_phone: str
    member_photo_url: str | None = None
    member_signature_url: str | None = None
    scheme_code: str
    scheme_name: str
    current_balance: Decimal
    minimum_maintained_balance: Decimal
    branch_code: str
    opened_at: datetime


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


class BranchCashTransactionOut(BaseModel):
    id: int
    transaction_code: str
    investment_application_code: str | None = None
    fixed_deposit_application_code: str | None = None
    member_registration_application_code: str | None = None
    share_number: str | None = None
    savings_application_code: str | None = None
    savings_account_number: str | None = None
    member_code: str | None = None
    member_name: str
    scheme_code: str | None = None
    scheme_name: str | None = None
    transaction_type: BranchCashTransactionType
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
    balance_after: Decimal | None = None


class BranchCashTransactionTypeSummaryOut(BaseModel):
    transaction_type: BranchCashTransactionType
    transaction_count: int
    total_amount: Decimal


class BranchCashDayOut(BaseModel):
    id: int
    branch_code: str
    branch_name: str
    business_date: date
    status: CashDayStatus
    accountant_approval_status: AccountantApprovalStatus
    opening_amount: Decimal | None = None
    opening_submitted_by_user_id: int | None = None
    opening_submitted_at: datetime | None = None
    opening_accepted_by_user_id: int | None = None
    opening_accepted_at: datetime | None = None
    opening_allocations: list[BranchCashDayOpeningAllocationOut] = Field(
        default_factory=list
    )
    total_accepted_opening_cash: Decimal
    cash_available_amount: Decimal
    bank_balance_before_opening: Decimal
    bank_balance_after_opening: Decimal | None = None
    bank_balance_after_closing: Decimal | None = None
    bank_balance_after_day: Decimal
    bank_transactions: list[BranchBankTransactionOut] = Field(default_factory=list)
    bank_outflows: list[BranchBankOutflowOut] = Field(default_factory=list)
    total_investment_collections: Decimal
    total_fixed_deposit_payments: Decimal
    total_savings_deposits: Decimal
    total_savings_withdrawals: Decimal
    total_member_registration_payments: Decimal
    total_share_purchase_payments: Decimal
    total_verified_transactions: int
    total_cash_received_count: int
    total_cash_received_amount: Decimal
    total_cash_withdrawal_count: int
    total_cash_withdrawal_amount: Decimal
    net_cash_movement: Decimal
    transactions_by_type: list[BranchCashTransactionTypeSummaryOut]
    expected_closing_amount: Decimal | None = None
    closing_amount: Decimal | None = None
    closing_difference: Decimal | None = None
    closing_submitted_by_user_id: int | None = None
    closing_submitted_at: datetime | None = None
    closing_approved_by_user_id: int | None = None
    closing_approved_at: datetime | None = None
    holiday_reason: str | None = None
    transactions: list[BranchCashTransactionOut] = Field(default_factory=list)
    fixed_deposit_savings_transfer_entries: list[
        FixedDepositSavingsTransferEntryOut
    ] = Field(default_factory=list)
    created_at: datetime


class BranchCashDayListOut(BaseModel):
    items: list[BranchCashDayOut]
    total: int
    limit: int
    offset: int


class CollectionAgentCurrentCashDayOut(BaseModel):
    cash_day_id: int
    business_date: date
    status: CashDayStatus


class BranchCashDayReportOut(BaseModel):
    from_date: date | None = None
    to_date: date | None = None
    all_dates: bool = False
    total_cash_days: int
    total_accountant_approved_days: int
    total_accountant_pending_days: int
    total_accountant_not_submitted_days: int
    total_accountant_returned_days: int
    total_verified_transactions: int
    total_cash_received_count: int
    total_cash_received_amount: Decimal
    total_cash_withdrawal_count: int
    total_cash_withdrawal_amount: Decimal
    net_cash_movement: Decimal
    bank_balance_at_start: Decimal
    bank_balance_at_end: Decimal
    total_bank_credits: Decimal
    total_super_admin_credit_count: int
    total_super_admin_credit_amount: Decimal
    super_admin_credits: list[BranchBankCreditOut] = Field(default_factory=list)
    super_admin_credit_limit: int
    super_admin_credit_offset: int
    total_bank_debits: Decimal
    total_bank_transactions: int
    bank_transactions: list[BranchBankTransactionOut]
    bank_transaction_limit: int
    bank_transaction_offset: int
    total_bank_outflow_count: int = Field(
        description="Approved outflow count; pending and rejected requests are excluded."
    )
    total_bank_outflow_amount: Decimal = Field(
        description="Amount debited for approved outflows only."
    )
    total_pending_bank_outflow_count: int = Field(
        description="Pending outflow requests; these have not debited the bank balance."
    )
    total_pending_bank_outflow_amount: Decimal = Field(
        description="Amount requested in pending outflows; not yet debited."
    )
    bank_outflows: list[BranchBankOutflowOut] = Field(default_factory=list)
    bank_outflow_limit: int
    bank_outflow_offset: int
    transactions_by_type: list[BranchCashTransactionTypeSummaryOut]
    total_fixed_deposit_savings_transfer_count: int
    total_fixed_deposit_savings_transfer_amount: Decimal
    fixed_deposit_savings_transfer_entries: list[
        FixedDepositSavingsTransferEntryOut
    ] = Field(default_factory=list)
    fixed_deposit_savings_transfer_limit: int
    fixed_deposit_savings_transfer_offset: int
    items: list[BranchCashDayOut]
    limit: int
    offset: int


class BranchCashDayStatusSummaryOut(BaseModel):
    business_date: date
    status: CashDayStatus
    accountant_approval_status: AccountantApprovalStatus


class BranchOnlineReceivedTypeSummaryOut(BaseModel):
    transaction_type: OnlineTransactionType
    transaction_count: int
    total_amount: Decimal


class BranchCashDaySummaryOut(BaseModel):
    from_date: date | None = None
    to_date: date | None = None
    all_dates: bool = False
    total_cash_days: int
    total_closed_cash_days: int
    total_not_closed_cash_days: int
    total_accountant_pending_days: int
    total_accountant_returned_days: int
    cash_days_not_closed: list[BranchCashDayStatusSummaryOut] = Field(
        default_factory=list
    )
    total_verified_cash_transaction_count: int
    total_cash_received_count: int
    total_cash_received_amount: Decimal
    total_cash_withdrawal_count: int
    total_cash_withdrawal_amount: Decimal
    net_cash_movement: Decimal
    cash_transactions_by_type: list[BranchCashTransactionTypeSummaryOut]
    total_fixed_deposit_savings_transfer_count: int
    total_fixed_deposit_savings_transfer_amount: Decimal
    total_online_verified_transaction_count: int
    total_online_received_amount: Decimal
    online_transactions_by_type: list[BranchOnlineReceivedTypeSummaryOut]
    total_received_count: int
    total_received_amount: Decimal
    total_super_admin_credit_count: int
    total_super_admin_credit_amount: Decimal
    super_admin_credits: list[BranchBankCreditOut] = Field(default_factory=list)
    super_admin_credit_limit: int
    super_admin_credit_offset: int
    total_bank_outflow_count: int = Field(
        description="Approved outflow count; pending and rejected requests are excluded."
    )
    total_bank_outflow_amount: Decimal = Field(
        description="Amount debited for approved outflows only."
    )
    total_pending_bank_outflow_count: int = Field(
        description="Pending outflow requests; these have not debited the bank balance."
    )
    total_pending_bank_outflow_amount: Decimal = Field(
        description="Amount requested in pending outflows; not yet debited."
    )
    bank_outflows: list[BranchBankOutflowOut] = Field(default_factory=list)
    bank_outflow_limit: int
    bank_outflow_offset: int
    bank_balance_at_start: Decimal
    bank_balance_at_end: Decimal
