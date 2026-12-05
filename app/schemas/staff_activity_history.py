from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


ApplicationType = Literal["member_registration", "savings", "shares"]
PaymentMethod = Literal["cash", "online", "not_set"]


class StaffActivityHistoryFiltersOut(BaseModel):
    application_type: ApplicationType | None
    from_date: date | None
    to_date: date | None
    all_dates: bool


class StaffActivityPaymentSummaryOut(BaseModel):
    payment_method: PaymentMethod
    application_count: int
    application_amount: Decimal


class StaffActivityTypeSummaryOut(BaseModel):
    application_type: ApplicationType
    application_count: int
    application_amount: Decimal
    payment_methods: list[StaffActivityPaymentSummaryOut] = Field(
        default_factory=list
    )


class StaffActivitySummaryOut(BaseModel):
    application_count: int
    application_amount: Decimal
    cash_application_count: int
    cash_application_amount: Decimal
    online_application_count: int
    online_application_amount: Decimal
    by_application_type: list[StaffActivityTypeSummaryOut] = Field(
        default_factory=list
    )


class StaffActivityRecordOut(BaseModel):
    application_code: str
    member_name: str
    application_type: ApplicationType
    status: str
    amount: Decimal
    payment_method: PaymentMethod
    created_at: datetime


class StaffActivityHistoryOut(BaseModel):
    filters: StaffActivityHistoryFiltersOut
    summary: StaffActivitySummaryOut
    total_records: int
    limit: int
    offset: int
    records: list[StaffActivityRecordOut] = Field(default_factory=list)
