from pydantic import BaseModel, Field

from app.schemas.fixed_deposit_cash_workflow import FixedDepositCashApplicationOut


class ApprovedFixedDepositAccountOut(FixedDepositCashApplicationOut):
    branch_code: str
    branch_name: str


class ApprovedFixedDepositAccountListOut(BaseModel):
    items: list[ApprovedFixedDepositAccountOut] = Field(default_factory=list)
    total: int
    limit: int
    offset: int
