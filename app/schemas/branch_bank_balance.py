from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, Field, field_validator, model_validator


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


class BranchBankOutflowOut(BaseModel):
    id: int
    bank_transaction_id: int
    transaction_type: Literal[
        "head_office_transfer",
        "staff_salary",
        "other_expense",
    ]
    amount: Decimal
    destination_account_number: str | None = None
    utr_number: str | None = None
    payee_name: str | None = None
    description: str | None = None
    business_date: date
    submitted_by_user_id: int
    submitted_by_name: str
    submitted_at: datetime
    bank_balance_after: Decimal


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
