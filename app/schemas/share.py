
from pydantic import BaseModel, ConfigDict, Field
from decimal import Decimal
from typing import Optional, Literal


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
