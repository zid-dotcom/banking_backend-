from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel


class FixedDepositSavingsTransferEntryOut(BaseModel):
    transfer_id: int
    transfer_code: str
    entry_type: Literal["savings_debit", "fixed_deposit_credit"]
    application_code: str
    member_code: str
    member_name: str
    savings_account_number: str
    fixed_deposit_account_number: str
    fixed_deposit_scheme_code: str
    fixed_deposit_scheme_name: str
    amount: Decimal
    balance_after: Decimal
    business_date: date
    occurred_at: datetime
    approved_by_user_id: int
    approved_by_name: str


class FixedDepositSavingsTransferCheckOut(BaseModel):
    savings_account_number: str
    member_code: str
    member_name: str
    current_balance: Decimal
    minimum_maintained_balance: Decimal
    fd_amount: Decimal
    sufficient_balance: bool
