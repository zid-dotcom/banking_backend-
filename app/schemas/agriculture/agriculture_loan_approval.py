
from datetime import datetime
from decimal import Decimal
from typing import Literal, Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)


class AgricultureLoanApprovalCreate(BaseModel):
    decision: Literal["APPROVED", "REJECTED"]

    approved_amount: Optional[Decimal] = Field(
        default=None,
        gt=0,
        max_digits=14,
        decimal_places=2,
    )

    interest_rate: Optional[Decimal] = Field(
        default=None,
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
    )

    interest_type: Optional[
        Literal["FLAT", "REDUCING"]
    ] = None

    tenure_months: Optional[int] = Field(
        default=None,
        gt=0,
    )

    repayment_frequency: Optional[
        Literal[
            "MONTHLY",
            "QUARTERLY",
            "HALF_YEARLY",
            "YEARLY",
            "AT_MATURITY",
        ]
    ] = None

    approval_remarks: Optional[str] = None
    rejection_reason: Optional[str] = None

    @model_validator(mode="after")
    def validate_decision(self):
        if self.decision == "APPROVED":
            required_fields = {
                "approved_amount": self.approved_amount,
                "interest_rate": self.interest_rate,
                "interest_type": self.interest_type,
                "tenure_months": self.tenure_months,
                "repayment_frequency": self.repayment_frequency,
            }

            missing = [
                field
                for field, value in required_fields.items()
                if value is None
            ]

            if missing:
                raise ValueError(
                    "Required for approval: " + ", ".join(missing)
                )

            if self.rejection_reason:
                raise ValueError(
                    "Rejection reason is not allowed for APPROVED decisions."
                )

        if self.decision == "REJECTED":
            if not self.rejection_reason or not self.rejection_reason.strip():
                raise ValueError(
                    "Rejection reason is required."
                )

            if any(
                value is not None
                for value in (
                    self.approved_amount,
                    self.interest_rate,
                    self.interest_type,
                    self.tenure_months,
                    self.repayment_frequency,
                )
            ):
                raise ValueError(
                    "Sanction terms must not be provided for REJECTED decisions."
                )

        return self


class AgricultureLoanApprovalResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    application_id: int
    decision: str
    approved_amount: Optional[Decimal] = None
    interest_rate: Optional[Decimal] = None
    interest_type: Optional[str] = None
    tenure_months: Optional[int] = None
    repayment_frequency: Optional[str] = None
    approval_remarks: Optional[str] = None
    rejection_reason: Optional[str] = None
    approved_by: int
    approved_at: datetime
    created_at: datetime
