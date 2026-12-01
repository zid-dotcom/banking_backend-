from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


InterestMethod = Literal["simple", "compound_monthly"]
SchemeStatus = Literal["active", "inactive"]


class DepositSchemeCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    min_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    max_amount: Decimal = Field(gt=0, max_digits=14, decimal_places=2)
    term_months: int = Field(ge=1, le=600)
    annual_interest_rate: Decimal = Field(ge=0, le=100, max_digits=6, decimal_places=3)
    interest_method: InterestMethod
    early_withdrawal_allowed: bool = False
    early_withdrawal_penalty_percent: Decimal = Field(
        default=Decimal("0"),
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
    )

    @model_validator(mode="after")
    def validate_scheme(self) -> "DepositSchemeCreate":
        if self.max_amount < self.min_amount:
            raise ValueError("max_amount must be greater than or equal to min_amount")
        if not self.early_withdrawal_allowed and self.early_withdrawal_penalty_percent != 0:
            raise ValueError("Penalty must be zero when early withdrawal is not allowed")
        return self


class DepositSchemeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    min_amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    max_amount: Decimal | None = Field(default=None, gt=0, max_digits=14, decimal_places=2)
    term_months: int | None = Field(default=None, ge=1, le=600)
    annual_interest_rate: Decimal | None = Field(
        default=None,
        ge=0,
        le=100,
        max_digits=6,
        decimal_places=3,
    )
    interest_method: InterestMethod | None = None
    early_withdrawal_allowed: bool | None = None
    early_withdrawal_penalty_percent: Decimal | None = Field(
        default=None,
        ge=0,
        le=100,
        max_digits=5,
        decimal_places=2,
    )


class DepositSchemeStatusUpdate(BaseModel):
    status: SchemeStatus


class DepositSchemeOut(BaseModel):
    id: int
    code: str
    name: str
    description: str | None
    min_amount: Decimal
    max_amount: Decimal
    term_months: int
    annual_interest_rate: Decimal
    interest_method: str
    early_withdrawal_allowed: bool
    early_withdrawal_penalty_percent: Decimal
    status: str
