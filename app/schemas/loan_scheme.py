from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


InterestMethod = Literal["flat", "reducing_balance"]
RepaymentFrequency = Literal["daily", "weekly", "monthly"]
ProcessingFeeType = Literal["none", "fixed", "percentage"]
SchemeStatus = Literal["active", "inactive"]


class LoanSchemeCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    min_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    max_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    annual_interest_rate: Decimal = Field(ge=0, le=100, max_digits=6, decimal_places=3)
    interest_method: InterestMethod
    min_tenure_months: int = Field(ge=1, le=600)
    max_tenure_months: int = Field(ge=1, le=600)
    repayment_frequency: RepaymentFrequency
    processing_fee_type: ProcessingFeeType = "none"
    processing_fee_value: Decimal = Field(default=Decimal("0"), ge=0, max_digits=12, decimal_places=2)
    guarantor_required: bool = False
    collateral_required: bool = False

    @model_validator(mode="after")
    def validate_scheme_terms(self) -> "LoanSchemeCreate":
        if self.max_amount < self.min_amount:
            raise ValueError("max_amount must be greater than or equal to min_amount")
        if self.max_tenure_months < self.min_tenure_months:
            raise ValueError("max_tenure_months must be greater than or equal to min_tenure_months")
        if self.processing_fee_type == "none" and self.processing_fee_value != 0:
            raise ValueError("processing_fee_value must be zero when processing_fee_type is none")
        if self.processing_fee_type == "percentage" and self.processing_fee_value > 100:
            raise ValueError("percentage processing fee cannot exceed 100")
        return self


class LoanSchemeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    min_amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    max_amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    annual_interest_rate: Decimal | None = Field(
        default=None,
        ge=0,
        le=100,
        max_digits=6,
        decimal_places=3,
    )
    interest_method: InterestMethod | None = None
    min_tenure_months: int | None = Field(default=None, ge=1, le=600)
    max_tenure_months: int | None = Field(default=None, ge=1, le=600)
    repayment_frequency: RepaymentFrequency | None = None
    processing_fee_type: ProcessingFeeType | None = None
    processing_fee_value: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=12,
        decimal_places=2,
    )
    guarantor_required: bool | None = None
    collateral_required: bool | None = None


class LoanSchemeStatusUpdate(BaseModel):
    status: SchemeStatus


class LoanSchemeOut(BaseModel):
    id: int
    code: str
    name: str
    description: str | None
    min_amount: Decimal
    max_amount: Decimal
    annual_interest_rate: Decimal
    interest_method: str
    min_tenure_months: int
    max_tenure_months: int
    repayment_frequency: str
    processing_fee_type: str
    processing_fee_value: Decimal
    guarantor_required: bool
    collateral_required: bool
    status: str
