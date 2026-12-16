from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class BranchSavingsWithdrawalLimitSet(BaseModel):
    daily_limit: Decimal = Field(gt=0, max_digits=14, decimal_places=2)


class BranchSavingsWithdrawalLimitOut(BaseModel):
    branch_code: str
    daily_limit: Decimal | None = None
    updated_by_user_id: int | None = None
    updated_at: datetime | None = None
