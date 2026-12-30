
from datetime import datetime
from decimal import Decimal
from typing import Optional, Literal

from pydantic import BaseModel, Field, ConfigDict, model_validator


class AgricultureLoanSchemeBase(BaseModel):
    scheme_name: str = Field(..., min_length=3, max_length=150)
    description: Optional[str] = None

    min_loan_amount: Decimal = Field(..., gt=0)
    max_loan_amount: Decimal = Field(..., gt=0)

    interest_rate: Decimal = Field(..., ge=0, le=100)

    interest_type: Literal["FLAT", "REDUCING"] = "REDUCING"

    tenure_months: int = Field(..., gt=0, le=600)

    repayment_frequency: Literal[
        "MONTHLY",
        "QUARTERLY",
        "HALF_YEARLY",
        "YEARLY",
        "AT_MATURITY",
    ] = "MONTHLY"

    processing_fee: Decimal = Field(
        default=Decimal("0.00"),
        ge=0,
    )

    requires_land_details: bool = True
    requires_cultivation_details: bool = True
    requires_guarantor: bool = False
    requires_security: bool = False

    security_description: Optional[str] = None
    eligibility_criteria: Optional[str] = None
    required_documents: Optional[str] = None

    @model_validator(mode="after")
    def validate_amounts(self):
        if self.max_loan_amount < self.min_loan_amount:
            raise ValueError(
                "Maximum loan amount must be greater than or equal to minimum loan amount"
            )

        if self.requires_security and not self.security_description:
            raise ValueError(
                "Security description is required when security is mandatory"
            )

        return self


class AgricultureLoanSchemeCreate(AgricultureLoanSchemeBase):
    pass


class AgricultureLoanSchemeUpdate(BaseModel):
    scheme_name: Optional[str] = Field(
        default=None,
        min_length=3,
        max_length=150,
    )
    description: Optional[str] = None

    min_loan_amount: Optional[Decimal] = Field(default=None, gt=0)
    max_loan_amount: Optional[Decimal] = Field(default=None, gt=0)

    interest_rate: Optional[Decimal] = Field(
        default=None,
        ge=0,
        le=100,
    )

    interest_type: Optional[
        Literal["FLAT", "REDUCING"]
    ] = None

    tenure_months: Optional[int] = Field(
        default=None,
        gt=0,
        le=600,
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

    processing_fee: Optional[Decimal] = Field(default=None, ge=0)

    requires_land_details: Optional[bool] = None
    requires_cultivation_details: Optional[bool] = None
    requires_guarantor: Optional[bool] = None
    requires_security: Optional[bool] = None

    security_description: Optional[str] = None
    eligibility_criteria: Optional[str] = None
    required_documents: Optional[str] = None

    status: Optional[Literal["ACTIVE", "INACTIVE"]] = None

    @model_validator(mode="after")
    def validate_update(self):
        if (
            self.min_loan_amount is not None
            and self.max_loan_amount is not None
            and self.max_loan_amount < self.min_loan_amount
        ):
            raise ValueError(
                "Maximum loan amount must be greater than or equal to minimum loan amount"
            )

        if self.requires_security is True and self.security_description == "":
            raise ValueError(
                "Security description is required when security is mandatory"
            )

        return self


class AgricultureLoanSchemeResponse(AgricultureLoanSchemeBase):
    id: int
    scheme_code: str
    status: str

    created_by: int
    updated_by: Optional[int] = None

    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
