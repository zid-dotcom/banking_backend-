from decimal import Decimal

from pydantic import BaseModel, Field


class MemberRegistrationSettingsOut(BaseModel):
    membership_fee: Decimal
    qr_image_url: str
    share_amount: Decimal
    initial_share_count: int
    initial_share_total: Decimal
    total_due: Decimal
