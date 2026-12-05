
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, model_validator
from decimal import Decimal
from typing import Optional, Literal, Self


class ShareCreate(BaseModel):
    member_application_id: int = Field(gt=0)
    number_of_shares: int = Field(gt=0)
    payment_method: Literal["ONLINE", "CASH"]
    referral_code: Optional[str] = None
    transaction_id: Optional[str] = None


class ShareUpdate(BaseModel):
    number_of_shares: Optional[int] = Field(
        default=None,
        gt=0,
    )
    payment_method: Optional[Literal["ONLINE", "CASH"]] = None
    referral_code: Optional[str] = None
    transaction_id: Optional[str] = None


class ShareResponse(BaseModel):
    id: int
    member_application_id: int
    member_code: str | None
    share_number: str
    source_type: str
    number_of_shares: int
    share_amount: Decimal
    total_amount: Decimal

    payment_method: str
    transaction_id: Optional[str] = None
    payment_proof: Optional[str] = None

    referral_code: Optional[str] = None
    status: str
    submitted_by: int

    model_config = ConfigDict(from_attributes=True)


class ShareWorkflowActorOut(BaseModel):
    user_id: int
    name: str
    username: str
    staff_code: str
    role: str
    role_code: str


class ShareWorkflowAuditOut(BaseModel):
    stage: str
    decision: str
    reviewed_by: ShareWorkflowActorOut
    reviewed_at: datetime
    note: str | None = None


class ShareWorkflowOut(BaseModel):
    id: int
    member_application_id: int
    member_code: str | None
    member_name: str
    share_number: str
    source_type: str
    number_of_shares: int
    share_amount: Decimal
    total_amount: Decimal
    payment_method: str
    transaction_id: str | None = None
    status: str
    workflow_stage: str
    workflow_audit: list[ShareWorkflowAuditOut] = Field(default_factory=list)
    created_at: datetime | None = None


class ShareCashReceiptDecision(BaseModel):
    status: Literal["received", "not_received"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_cash_not_received(self) -> Self:
        if self.status == "not_received" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when cash was not received")
        return self


class ShareCashAccountantDecision(BaseModel):
    status: Literal["credited", "not_credited"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_cash_not_credited(self) -> Self:
        if self.status == "not_credited" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when cash is not credited")
        return self


class ShareManagerDecision(BaseModel):
    status: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_rejected(self) -> Self:
        if self.status == "rejected" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when rejecting share purchases")
        return self
