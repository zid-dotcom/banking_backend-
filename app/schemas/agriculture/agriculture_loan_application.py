from datetime import datetime
from decimal import Decimal
from typing import Optional

from pydantic import (
    BaseModel,
    Field,
    ConfigDict,
)


class AgricultureLoanApplicationCreate(BaseModel):

    farmer_id: int = Field(..., gt=0)
    scheme_id: int = Field(..., gt=0)

    requested_amount: Decimal = Field(..., gt=0)

    # If not supplied, the scheme's tenure will be used.
    tenure_months: Optional[int] = Field(
        default=None,
        gt=0,
        le=600,
    )

    loan_purpose: str = Field(
        ...,
        min_length=5,
        max_length=3000,
    )

    agricultural_activity: Optional[str] = Field(
        default=None,
        max_length=200,
    )

    expected_income: Optional[Decimal] = Field(
        default=None,
        ge=0,
    )

    existing_loan_details: Optional[str] = None

    remarks: Optional[str] = None


class AgricultureLoanApplicationUpdate(BaseModel):

    requested_amount: Optional[Decimal] = Field(
        default=None,
        gt=0,
    )

    tenure_months: Optional[int] = Field(
        default=None,
        gt=0,
        le=600,
    )

    loan_purpose: Optional[str] = Field(
        default=None,
        min_length=5,
        max_length=3000,
    )

    agricultural_activity: Optional[str] = Field(
        default=None,
        max_length=200,
    )

    expected_income: Optional[Decimal] = Field(
        default=None,
        ge=0,
    )

    existing_loan_details: Optional[str] = None
    remarks: Optional[str] = None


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