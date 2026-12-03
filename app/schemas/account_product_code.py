from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


AccountProductType = Literal["savings", "fixed_deposit", "recurring_deposit"]


class AccountProductCodeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    product_type: AccountProductType
    bank_code: str = Field(pattern=r"^\d{2}$")


class AccountProductCodeOut(BaseModel):
    id: int
    product_type: AccountProductType
    bank_code: str
    created_by: int
    created_at: datetime
