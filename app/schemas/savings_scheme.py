from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field, model_validator


SchemeStatus = Literal["active", "inactive"]


class SavingsSchemeCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    min_opening_balance: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    minimum_maintained_balance: Decimal = Field(ge=0, max_digits=14, decimal_places=2)
    annual_interest_rate: Decimal = Field(ge=0, le=100, max_digits=6, decimal_places=3)

    @model_validator(mode="after")
    def validate_balance_rules(self) -> "SavingsSchemeCreate":
        if self.min_opening_balance < self.minimum_maintained_balance:
            raise ValueError(
                "min_opening_balance must be greater than or equal to "
                "minimum_maintained_balance"
            )
        return self


class SavingsSchemeUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    min_opening_balance: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=2,
    )
    minimum_maintained_balance: Decimal | None = Field(
        default=None,
        ge=0,
        max_digits=14,
        decimal_places=2,
    )
    annual_interest_rate: Decimal | None = Field(
        default=None,
        ge=0,
        le=100,
        max_digits=6,
        decimal_places=3,
    )


class SavingsSchemeStatusUpdate(BaseModel):
    status: SchemeStatus


class SavingsSchemeOut(BaseModel):
    id: int
    code: str
    name: str
    description: str | None
    min_opening_balance: Decimal
    minimum_maintained_balance: Decimal
    annual_interest_rate: Decimal
    status: str
