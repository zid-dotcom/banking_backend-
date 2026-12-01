from decimal import Decimal

from pydantic import BaseModel, Field


class MemberRegistrationSettingsOut(BaseModel):
    membership_fee: Decimal
    qr_image_url: str
