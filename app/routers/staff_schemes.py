from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.schemas.deposit_scheme import DepositSchemeOut
from app.schemas.investment_scheme import InvestmentSchemeOut
from app.schemas.loan_scheme import LoanSchemeOut
from app.schemas.savings_scheme import SavingsSchemeOut
from app.services import (
    deposit_scheme_service,
    investment_scheme_service,
    loan_scheme_service,
    savings_scheme_service,
)

router = APIRouter()


@router.get(
    "/staff/savings-schemes",
    response_model=list[SavingsSchemeOut],
    tags=["Staff Scheme APIs"],
)
def list_staff_savings_schemes(
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    return savings_scheme_service.list_savings_schemes(db)


@router.get(
    "/staff/loan-schemes",
    response_model=list[LoanSchemeOut],
    tags=["Staff Scheme APIs"],
)
def list_staff_loan_schemes(
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    return loan_scheme_service.list_loan_schemes(db)


@router.get(
    "/staff/fd-schemes",
    response_model=list[DepositSchemeOut],
    tags=["Staff Scheme APIs"],
)
def list_staff_fd_schemes(
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    return deposit_scheme_service.list_deposit_schemes(db)


@router.get(
    "/staff/investment-schemes",
    response_model=list[InvestmentSchemeOut],
    tags=["Staff Scheme APIs"],
)
def list_staff_investment_schemes(
    active_only: bool = Query(
        default=False,
        description="Set true to return only schemes available for new enrollments.",
    ),
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    return investment_scheme_service.list_investment_schemes(db, active_only)
