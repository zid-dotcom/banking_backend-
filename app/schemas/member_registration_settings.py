from decimal import Decimal

from pydantic import BaseModel, Field


class MemberRegistrationSettingsOut(BaseModel):
    membership_fee: Decimal
    qr_image_url: str
    account_number: str | None = None
    ifsc_code: str | None = None
    bank_name: str | None = None
    share_amount: Decimal
    initial_share_count: int
    initial_share_total: Decimal
    total_due: Decimal


class MemberRegistrationBankDetailsOut(BaseModel):
    account_number: str
    ifsc_code: str
    bank_name: str
