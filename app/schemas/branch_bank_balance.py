from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Self

from pydantic import (
    BaseModel,
    Field,
    computed_field,
    field_validator,
    model_validator,
)


class BranchBankCreditCreate(BaseModel):
    amount: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    note: str | None = Field(default=None, max_length=1000)

    @field_validator("note")
    @classmethod
    def normalize_note(cls, value: str | None) -> str | None:
        return value.strip() or None if value is not None else None


class BranchBankOutflowCreate(BaseModel):
    transaction_type: Literal[
        "head_office_transfer",
        "staff_salary",
        "other_expense",
    ]
    amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    destination_account_number: str | None = Field(default=None, max_length=80)
    utr_number: str | None = Field(default=None, min_length=3, max_length=120)
    payee_name: str | None = Field(default=None, max_length=150)
    description: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def normalize_and_validate_details(self) -> Self:
        for field_name in (
            "destination_account_number",
            "utr_number",
            "payee_name",
            "description",
        ):
            value = getattr(self, field_name)
            if value is not None:
                setattr(self, field_name, value.strip() or None)
        if (
            self.transaction_type == "head_office_transfer"
            and not self.destination_account_number
        ):
            raise ValueError(
                "A destination account number is required for Head Office transfers"
            )
        return self


class BranchBankOutflowDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def normalize_decision_note(self) -> Self:
        if self.note is not None:
            self.note = self.note.strip() or None
        if self.decision == "rejected" and not self.note:
            raise ValueError("A note is required when rejecting an outflow")
        return self


class BranchBankCreditOut(BaseModel):
    id: int
    amount: Decimal
    balance_after: Decimal
    credited_by_user_id: int
    credited_by_name: str
    credited_at: datetime
    note: str | None = None


class BranchBankTransactionOut(BaseModel):
    id: int
    cash_day_id: int | None = None
    transaction_type: str
    direction: str
    amount: Decimal
    balance_after: Decimal
    business_date: date
    actor_user_id: int
    actor_name: str
    occurred_at: datetime
    note: str | None = None


class BranchBankOutflowAuditEntry(BaseModel):
    action: Literal["submitted", "approved", "rejected"]
    actor_user_id: int
    actor_name: str
    occurred_at: datetime
    note: str | None = None


class BranchBankOutflowOut(BaseModel):
    id: int
    bank_transaction_id: int | None = None
    transaction_type: Literal[
        "head_office_transfer",
        "staff_salary",
        "other_expense",
    ]
    amount: Decimal
    status: Literal["pending", "approved", "rejected"]
    destination_account_number: str | None = None
    utr_number: str | None = None
    payee_name: str | None = None
    description: str | None = None
    business_date: date
    submitted_by_user_id: int
    submitted_by_name: str
    submitted_at: datetime
    reviewed_by_user_id: int | None = None
    reviewed_by_name: str | None = None
    reviewed_at: datetime | None = None
    review_note: str | None = None
    bank_balance_after: Decimal | None = None
    payment_proof_endpoint: str | None = Field(
        default=None,
        description=(
            "Authenticated endpoint that returns a short-lived URL for the private "
            "payment proof."
        ),
    )

    @computed_field
    @property
    def workflow_audit(self) -> list[BranchBankOutflowAuditEntry]:
        audit = [
            BranchBankOutflowAuditEntry(
                action="submitted",
                actor_user_id=self.submitted_by_user_id,
                actor_name=self.submitted_by_name,
                occurred_at=self.submitted_at,
                note=self.description,
            )
        ]
        action = (
            "approved"
            if self.status == "approved"
            else "rejected"
            if self.status == "rejected"
            else None
        )
        if (
            action is not None
            and self.reviewed_by_user_id is not None
            and self.reviewed_by_name is not None
            and self.reviewed_at is not None
        ):
            audit.append(
                BranchBankOutflowAuditEntry(
                    action=action,
                    actor_user_id=self.reviewed_by_user_id,
                    actor_name=self.reviewed_by_name,
                    occurred_at=self.reviewed_at,
                    note=self.review_note,
                )
            )
        return audit


class BranchBankOutflowListOut(BaseModel):
    items: list[BranchBankOutflowOut]
    total: int
    limit: int
    offset: int


class BranchBankOutflowPaymentProofOut(BaseModel):
    payment_proof_url: str
    expires_in_seconds: int


class BranchBankBalanceOut(BaseModel):
    branch_code: str
    branch_name: str
    current_balance: Decimal
    total_credits: int
    limit: int
    offset: int
    credits: list[BranchBankCreditOut]
    total_transactions: int = 0
    transactions: list[BranchBankTransactionOut] = Field(default_factory=list)
    total_bank_outflows: int = 0
    bank_outflows: list[BranchBankOutflowOut] = Field(default_factory=list)
