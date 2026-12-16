from datetime import date
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.branch_cash_day import BranchCashDay, BranchCashTransaction
from app.models.user import User
from app.schemas.branch_cash_day import (
    BranchCashDayReportOut,
    BranchCashTransactionTypeSummaryOut,
)
from app.services.branch_cash_day_common import _branch_for_user, _day_out


def get_cash_day_report(
    db: Session,
    staff: User,
    role_code: str,
    limit: int,
    offset: int,
    from_date: date | None,
    to_date: date | None,
    all_dates: bool = False,
) -> BranchCashDayReportOut:
    if all_dates and (from_date is not None or to_date is not None):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "all_dates=true cannot be combined with from_date or to_date",
        )
    if from_date and to_date and from_date > to_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "from_date must not be after to_date",
        )
    branch = _branch_for_user(db, staff, role_code)
    day_filters = [
        BranchCashDay.branch_office_id == branch.id,
        BranchCashDay.status != "holiday",
    ]
    if from_date:
        day_filters.append(BranchCashDay.business_date >= from_date)
    if to_date:
        day_filters.append(BranchCashDay.business_date <= to_date)

    days_query = db.query(BranchCashDay).filter(*day_filters)
    total_cash_days = days_query.count()
    cash_day_status_counts = dict(
        db.query(BranchCashDay.status, func.count(BranchCashDay.id))
        .filter(*day_filters)
        .group_by(BranchCashDay.status)
        .all()
    )
    returned_for_correction_count = days_query.filter(
        BranchCashDay.status == "open",
        BranchCashDay.closing_submitted_at.is_not(None),
    ).count()
    not_submitted_count = cash_day_status_counts.get("awaiting_cashier", 0) + (
        days_query.filter(
            BranchCashDay.status == "open",
            BranchCashDay.closing_submitted_at.is_(None),
        ).count()
    )
    days = (
        days_query.order_by(
            BranchCashDay.business_date.desc(),
            BranchCashDay.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )

    transaction_types = (
        "member_registration_payment",
        "share_purchase_payment",
        "savings_opening_payment",
        "investment_enrollment_payment",
        "investment_payment",
        "deposit",
        "withdrawal",
    )
    totals = {
        transaction_type: [0, Decimal("0.00")]
        for transaction_type in transaction_types
    }
    summary_rows = (
        db.query(
            BranchCashTransaction.transaction_type,
            func.count(BranchCashTransaction.id),
            func.sum(BranchCashTransaction.amount),
        )
        .join(
            BranchCashDay,
            BranchCashDay.id == BranchCashTransaction.cash_day_id,
        )
        .filter(
            *day_filters,
            BranchCashTransaction.status == "verified",
        )
        .group_by(BranchCashTransaction.transaction_type)
        .all()
    )
    for transaction_type, count, amount in summary_rows:
        totals[transaction_type] = [count, amount or Decimal("0.00")]

    transactions_by_type = [
        BranchCashTransactionTypeSummaryOut(
            transaction_type=transaction_type,
            transaction_count=count,
            total_amount=amount,
        )
        for transaction_type, (count, amount) in totals.items()
    ]
    total_verified_transactions = sum(count for count, _ in totals.values())
    total_cash_received_count = sum(
        count
        for transaction_type, (count, _) in totals.items()
        if transaction_type != "withdrawal"
    )
    total_cash_received_amount = sum(
        (
            amount
            for transaction_type, (_, amount) in totals.items()
            if transaction_type != "withdrawal"
        ),
        Decimal("0.00"),
    )
    total_cash_withdrawal_count, total_cash_withdrawal_amount = totals["withdrawal"]

    return BranchCashDayReportOut(
        from_date=from_date,
        to_date=to_date,
        all_dates=all_dates or (from_date is None and to_date is None),
        total_cash_days=total_cash_days,
        total_accountant_approved_days=cash_day_status_counts.get("approved", 0),
        total_accountant_pending_days=cash_day_status_counts.get(
            "awaiting_accountant",
            0,
        ),
        total_accountant_not_submitted_days=not_submitted_count,
        total_accountant_returned_days=returned_for_correction_count,
        total_verified_transactions=total_verified_transactions,
        total_cash_received_count=total_cash_received_count,
        total_cash_received_amount=total_cash_received_amount,
        total_cash_withdrawal_count=total_cash_withdrawal_count,
        total_cash_withdrawal_amount=total_cash_withdrawal_amount,
        net_cash_movement=(
            total_cash_received_amount - total_cash_withdrawal_amount
        ),
        transactions_by_type=transactions_by_type,
        items=[_day_out(db, day) for day in days],
        limit=limit,
        offset=offset,
    )
