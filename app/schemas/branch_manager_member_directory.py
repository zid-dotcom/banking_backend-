from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from app.schemas.member_auth import (
    MemberProfileOut,
    MemberSavingsAccountDetailsOut,
)


class BranchManagerApprovedMemberSummaryOut(BaseModel):
    member_id: int
    application_code: str
    member_code: str
    full_name: str
    phone: str
    approved_at: datetime | None


class BranchManagerApprovedMemberListOut(BaseModel):
    items: list[BranchManagerApprovedMemberSummaryOut]
    total: int
    limit: int
    offset: int


class BranchManagerApprovedMemberProfileOut(MemberProfileOut):
    member_id: int


class BranchManagerApprovedMemberSavingsOut(BaseModel):
    total_savings_balance: Decimal
    savings_accounts: list[MemberSavingsAccountDetailsOut]
