from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.branch_accountant_online_transaction_report import (
    BranchAccountantOnlineTransactionReportOut,
)
from app.schemas.branch_cash_day import (
    BranchCashDayReportOut,
    BranchCashDaySummaryOut,
)
from app.services import superadmin_branch_report_service

router = APIRouter()


@router.get(
    "/super-admin/branches/{branch_code}/cash-days/report",
    response_model=BranchCashDayReportOut,
    tags=["Super Admin Branch Cash Reports"],
    summary="Get a branch cash-day report",
    description=(
        "Defaults to today's Asia/Kolkata business date. Provide a date range or "
        "all_dates=true for historical reports."
    ),
)
def get_super_admin_branch_cash_day_report(
    branch_code: Annotated[str, Path(min_length=1, max_length=30)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    all_dates: Annotated[bool, Query()] = False,
    db: Session = Depends(get_db),
    _super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return superadmin_branch_report_service.get_branch_cash_day_report(
        db,
        branch_code,
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


@router.get(
    "/super-admin/branches/{branch_code}/online-transactions/report",
    response_model=BranchAccountantOnlineTransactionReportOut,
    response_model_exclude_none=True,
    tags=["Super Admin Branch Cash Reports"],
    summary="Get a branch online-payment report",
    description=(
        "Defaults to today's Asia/Kolkata business date. Provide a date range or "
        "all_dates=true for historical reports. Credited totals reflect Accountant "
        "credit verification; Manager approval is reported separately."
    ),
)
async def get_super_admin_branch_online_transaction_report(
    branch_code: Annotated[str, Path(min_length=1, max_length=30)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    all_dates: Annotated[bool, Query()] = False,
    db: Session = Depends(get_db),
    _super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return await superadmin_branch_report_service.get_branch_online_transaction_report(
        db,
        branch_code,
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


@router.get(
    "/super-admin/branches/{branch_code}/cash-days/summary",
    response_model=BranchCashDaySummaryOut,
    tags=["Super Admin Branch Cash Reports"],
    summary="Get branch cash and online receipt totals",
    description=(
        "Defaults to today's Asia/Kolkata business date. Provide both from_date and "
        "to_date for a range, or all_dates=true for all history."
    ),
)
async def get_super_admin_branch_cash_day_summary(
    branch_code: Annotated[str, Path(min_length=1, max_length=30)],
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    all_dates: Annotated[bool, Query()] = False,
    outflow_limit: Annotated[int, Query(ge=1, le=100)] = 50,
    outflow_offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    _super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return await superadmin_branch_report_service.get_branch_cash_day_summary(
        db,
        branch_code,
        from_date,
        to_date,
        all_dates,
        outflow_limit,
        outflow_offset,
    )
