from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from app.schemas.member_auth import (
    MemberProfileOut,
    MemberSavingsAccountDetailsOut,
)


class ApprovedMemberSummaryOut(BaseModel):
    member_id: int
    application_code: str
    member_code: str
    full_name: str
    phone: str
    approved_at: datetime | None
    member_password_set: bool


class ApprovedMemberListOut(BaseModel):
    items: list[ApprovedMemberSummaryOut]
    total: int
    limit: int
    offset: int


class ApprovedMemberProfileOut(MemberProfileOut):
    member_id: int
    member_password_set: bool


class ApprovedMemberSavingsOut(BaseModel):
    total_savings_balance: Decimal
    savings_accounts: list[MemberSavingsAccountDetailsOut]
