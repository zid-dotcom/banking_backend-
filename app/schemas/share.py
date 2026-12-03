
from pydantic import BaseModel, ConfigDict, Field
from decimal import Decimal
from typing import Optional


class ShareCreate(BaseModel):
    number_of_shares: int = Field(gt=0)
    payment_method: str
    referral_code: Optional[str] = None


class ShareUpdate(BaseModel):
    number_of_shares: Optional[int] = Field(default=None, gt=0)
    payment_method: Optional[str] = None
    referral_code: Optional[str] = None


class ShareResponse(BaseModel):
    id: int
    user_id: int
    share_number: str
    number_of_shares: int
    share_amount: Decimal
    total_amount: Decimal
    payment_method: str
    referral_code: Optional[str]
    status: str

    model_config = ConfigDict(from_attributes=True)
