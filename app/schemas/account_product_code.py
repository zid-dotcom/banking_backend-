from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


_PRODUCT_TYPE_PATTERN = r"^[a-z][a-z0-9_]{1,29}$"


class AccountProductTypeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    product_type: str | None = Field(
        default=None,
        max_length=30,
        min_length=2,
        pattern=_PRODUCT_TYPE_PATTERN,
        description=(
            "Optional internal code. When omitted, it is generated from display_name."
        ),
    )
    display_name: str = Field(min_length=2, max_length=100)


class AccountProductTypeOut(BaseModel):
    id: int
    product_type: str
    display_name: str
    created_by: int | None
    created_at: datetime


class AccountProductCodeCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    product_type: str = Field(
        min_length=2,
        max_length=30,
        pattern=_PRODUCT_TYPE_PATTERN,
    )
    bank_code: str = Field(pattern=r"^\d{2}$")


class AccountProductCodeOut(BaseModel):
    id: int
    product_type: str
    bank_code: str
    created_by: int
    created_at: datetime
