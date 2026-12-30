from datetime import datetime
from decimal import Decimal
from typing import Optional, Literal

from pydantic import BaseModel, Field, ConfigDict, model_validator


class AgricultureLoanVerificationCreate(BaseModel):

    farmer_identity_verified: bool = False
    farmer_registration_verified: bool = False
    land_details_verified: bool = False
    cultivation_details_verified: bool = False
    income_details_verified: bool = False
    existing_loan_details_verified: bool = False
    documents_verified: bool = False

    verification_remarks: Optional[str] = None

    recommended_amount: Optional[Decimal] = Field(
        default=None,
        gt=0,
    )

    decision: Literal["VERIFIED", "REJECTED"]

    rejection_reason: Optional[str] = None

    @model_validator(mode="after")
    def validate_decision(self):

        if self.decision == "REJECTED":
            if not self.rejection_reason or not self.rejection_reason.strip():
                raise ValueError(
                    "Rejection reason is required when decision is REJECTED"
                )

        if self.decision == "VERIFIED":
            if self.rejection_reason:
                raise ValueError(
                    "Rejection reason is not allowed for VERIFIED decision"
                )

            required_checks = [
                self.farmer_identity_verified,
                self.farmer_registration_verified,
                self.land_details_verified,
                self.income_details_verified,
                self.existing_loan_details_verified,
                self.documents_verified,
            ]

            if not all(required_checks):
                raise ValueError(
                    "All mandatory verification checks must be completed before verification"
                )

        return self


class AgricultureLoanVerificationResponse(BaseModel):

    id: int
    application_id: int

    farmer_identity_verified: bool
    farmer_registration_verified: bool
    land_details_verified: bool
    cultivation_details_verified: bool
    income_details_verified: bool
    existing_loan_details_verified: bool
    documents_verified: bool

    verification_remarks: Optional[str] = None
    recommended_amount: Optional[Decimal] = None

    decision: str
    rejection_reason: Optional[str] = None

    verified_by: int
    verified_at: datetime
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class AgricultureLoanApplicationResponse(BaseModel):
    id: int
    application_number: str

    farmer_id: int
    scheme_id: int

    requested_amount: Decimal
    interest_rate: Decimal
    interest_type: str
    tenure_months: int
    repayment_frequency: str

    loan_purpose: str
    agricultural_activity: Optional[str] = None
    expected_income: Optional[Decimal] = None
    existing_loan_details: Optional[str] = None
    remarks: Optional[str] = None

    status: str

    application_date: datetime
    submitted_at: Optional[datetime] = None

    created_by: int
    updated_by: Optional[int] = None

    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)