from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field


class ShareSettingCreate(BaseModel):
    share_amount: Decimal = Field(gt=0)


class ShareSettingUpdate(BaseModel):
    share_amount: Decimal = Field(gt=0)


class ShareSettingResponse(BaseModel):
    id: int
    share_amount: Decimal
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
