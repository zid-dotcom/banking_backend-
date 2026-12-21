from typing import Literal, Self

from pydantic import BaseModel, Field, model_validator

from app.schemas.account_application import AccountApplicationOut
from app.schemas.savings_cash_workflow import SavingsCashReviewOut


class FixedDepositCashApplicationOut(AccountApplicationOut):
    account_type: Literal["fixed_deposit"] = "fixed_deposit"
    workflow_stage: Literal[
        "cashier_pending",
        "accountant_pending",
        "manager_pending",
        "approved",
        "rejected",
    ]
    workflow_audit: list[SavingsCashReviewOut] = Field(default_factory=list)
    cash_transaction_code: str | None = None
    account_number: str | None = None


class FixedDepositCashierDecision(BaseModel):
    status: Literal["received", "not_received"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_cash_not_received(self) -> Self:
        if self.status == "not_received" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when cash was not received")
        return self


class FixedDepositCashAccountantDecision(BaseModel):
    status: Literal["approved", "not_approved"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_not_approved(self) -> Self:
        if self.status == "not_approved" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when cash is not approved")
        return self


class FixedDepositCashManagerDecision(BaseModel):
    status: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_rejected(self) -> Self:
        if self.status == "rejected" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when rejecting the FD application")
        return self
