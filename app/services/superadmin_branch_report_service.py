from datetime import date

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.office import Office
from app.schemas.branch_accountant_online_transaction_report import (
    BranchAccountantOnlineTransactionReportOut,
)
from app.schemas.branch_cash_day import (
    BranchCashDayReportOut,
    BranchCashDaySummaryOut,
)
from app.services.branch_accountant_online_transaction_service import (
    get_online_transaction_report,
)
from app.services.branch_cash_day_common import _business_today
from app.services.branch_cash_day_report_service import get_cash_day_report
from app.services.branch_cash_day_summary_service import (
    get_branch_cash_day_summary as get_staff_cash_day_summary,
)


def _branch_by_code(db: Session, branch_code: str) -> Office:
    normalized_code = branch_code.strip().upper()
    if not normalized_code:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "branch_code cannot be blank",
        )
    branch = (
        db.query(Office)
        .filter(
            Office.code == normalized_code,
            Office.office_type == "branch",
        )
        .first()
    )
    if branch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Branch not found")
    if not is_office_active(db, branch.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Branch is not active")
    return branch


def _report_dates(
    from_date: date | None,
    to_date: date | None,
    all_dates: bool,
) -> tuple[date | None, date | None]:
    if all_dates:
        if from_date is not None or to_date is not None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "all_dates=true cannot be combined with from_date or to_date",
            )
        return None, None
    if from_date is None and to_date is None:
        today = _business_today()
        return today, today
    return from_date, to_date


def get_branch_cash_day_report(
    db: Session,
    branch_code: str,
    limit: int,
    offset: int,
    from_date: date | None,
    to_date: date | None,
    all_dates: bool,
) -> BranchCashDayReportOut:
    branch = _branch_by_code(db, branch_code)
    from_date, to_date = _report_dates(from_date, to_date, all_dates)
    return get_cash_day_report(
        db,
        None,
        "SUPER_ADMIN",
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
        branch_override=branch,
    )


async def get_branch_online_transaction_report(
    db: Session,
    branch_code: str,
    limit: int,
    offset: int,
    from_date: date | None,
    to_date: date | None,
    all_dates: bool,
) -> BranchAccountantOnlineTransactionReportOut:
    branch = _branch_by_code(db, branch_code)
    from_date, to_date = _report_dates(from_date, to_date, all_dates)
    return await get_online_transaction_report(
        db,
        None,
        limit,
        offset,
        from_date,
        to_date,
        role_code="SUPER_ADMIN",
        all_dates=all_dates,
        branch_override=branch,
    )


async def get_branch_cash_day_summary(
    db: Session,
    branch_code: str,
    from_date: date | None,
    to_date: date | None,
    all_dates: bool,
    outflow_limit: int,
    outflow_offset: int,
) -> BranchCashDaySummaryOut:
    branch = _branch_by_code(db, branch_code)
    return await get_staff_cash_day_summary(
        db,
        None,
        "SUPER_ADMIN",
        from_date,
        to_date,
        all_dates,
        outflow_limit,
        outflow_offset,
        branch_override=branch,
    )
