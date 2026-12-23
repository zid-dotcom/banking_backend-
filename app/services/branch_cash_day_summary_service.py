from datetime import date
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session, aliased

from app.models.branch_bank_balance import (
    BranchBankAccount,
    BranchBankOutflow,
    BranchBankTransaction,
)
from app.models.branch_cash_day import BranchCashDay, BranchCashTransaction
from app.models.office import Office
from app.models.user import User
from app.schemas.branch_bank_balance import (
    BranchBankCreditOut,
    BranchBankOutflowOut,
)
from app.schemas.branch_cash_day import (
    BranchCashDayStatusSummaryOut,
    BranchCashDaySummaryOut,
    BranchCashTransactionTypeSummaryOut,
    BranchOnlineReceivedTypeSummaryOut,
)
from app.services.branch_accountant_online_transaction_service import (
    get_online_transaction_report,
)
from app.services.branch_cash_day_common import _branch_for_user, _business_today
from app.services.fixed_deposit_savings_transfer_service import transfer_totals

_MONEY_ZERO = Decimal("0.00")
_CASH_TRANSACTION_TYPES = (
    "member_registration_payment",
    "share_purchase_payment",
    "savings_opening_payment",
    "investment_enrollment_payment",
    "investment_payment",
    "fixed_deposit_payment",
    "deposit",
    "withdrawal",
)


def _summary_date_range(
    from_date: date | None,
    to_date: date | None,
    all_dates: bool,
) -> tuple[date | None, date | None, bool]:
    if all_dates and (from_date is not None or to_date is not None):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "all_dates=true cannot be combined with from_date or to_date",
        )
    if all_dates:
        return None, None, True
    if from_date is None and to_date is None:
        today = _business_today()
        return today, today, False
    if from_date is None or to_date is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "from_date and to_date must be provided together",
        )
    if from_date > to_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "from_date must not be after to_date",
        )
    return from_date, to_date, False


def _bank_balance_at_start(
    db: Session,
    branch_id: int,
    from_date: date | None,
) -> Decimal:
    if from_date is None:
        return _MONEY_ZERO
    transaction = (
        db.query(BranchBankTransaction)
        .join(
            BranchBankAccount,
            BranchBankAccount.id == BranchBankTransaction.branch_bank_account_id,
        )
        .filter(
            BranchBankAccount.branch_office_id == branch_id,
            BranchBankTransaction.business_date < from_date,
        )
        .order_by(
            BranchBankTransaction.business_date.desc(),
            BranchBankTransaction.created_at.desc(),
            BranchBankTransaction.id.desc(),
        )
        .first()
    )
    return transaction.balance_after if transaction is not None else _MONEY_ZERO


def _bank_balance_at_end(
    db: Session,
    branch_id: int,
    to_date: date | None,
) -> Decimal:
    query = (
        db.query(BranchBankTransaction)
        .join(
            BranchBankAccount,
            BranchBankAccount.id == BranchBankTransaction.branch_bank_account_id,
        )
        .filter(BranchBankAccount.branch_office_id == branch_id)
    )
    if to_date is not None:
        query = query.filter(BranchBankTransaction.business_date <= to_date)
    transaction = (
        query
        .order_by(
            BranchBankTransaction.business_date.desc(),
            BranchBankTransaction.created_at.desc(),
            BranchBankTransaction.id.desc(),
        )
        .first()
    )
    if transaction is not None:
        return transaction.balance_after
    if to_date is None or to_date >= _business_today():
        account = (
            db.query(BranchBankAccount)
            .filter(BranchBankAccount.branch_office_id == branch_id)
            .first()
        )
        if account is not None:
            return account.balance
    return _MONEY_ZERO


async def get_branch_cash_day_summary(
    db: Session,
    staff: User | None,
    role_code: str,
    from_date: date | None = None,
    to_date: date | None = None,
    all_dates: bool = False,
    outflow_limit: int = 50,
    outflow_offset: int = 0,
    branch_override: Office | None = None,
) -> BranchCashDaySummaryOut:
    from_date, to_date, all_dates = _summary_date_range(
        from_date,
        to_date,
        all_dates,
    )
    if branch_override is None:
        if staff is None:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "A staff member or explicit branch is required for a cash-day summary",
            )
        branch = _branch_for_user(db, staff, role_code)
    else:
        branch = branch_override
    day_filters = [
        BranchCashDay.branch_office_id == branch.id,
        BranchCashDay.status != "holiday",
    ]
    if from_date is not None:
        day_filters.append(BranchCashDay.business_date >= from_date)
    if to_date is not None:
        day_filters.append(BranchCashDay.business_date <= to_date)
    cash_days = (
        db.query(BranchCashDay)
        .filter(*day_filters)
        .order_by(BranchCashDay.business_date)
        .all()
    )
    status_counts = dict(
        db.query(BranchCashDay.status, func.count(BranchCashDay.id))
        .filter(*day_filters)
        .group_by(BranchCashDay.status)
        .all()
    )
    closed_days = status_counts.get("approved", 0)
    not_closed_days = [
        BranchCashDayStatusSummaryOut(
            business_date=day.business_date,
            status=day.status,
            accountant_approval_status=(
                "returned_for_correction"
                if day.status == "open" and day.closing_submitted_at is not None
                else {
                    "awaiting_accountant": "pending",
                    "approved": "approved",
                    "holiday": "not_applicable",
                }.get(day.status, "not_submitted")
            ),
        )
        for day in cash_days
        if day.status != "approved"
    ]

    cash_totals = {
        transaction_type: [0, _MONEY_ZERO]
        for transaction_type in _CASH_TRANSACTION_TYPES
    }
    cash_rows = (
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
    for transaction_type, count, amount in cash_rows:
        cash_totals[transaction_type] = [
            count,
            amount or _MONEY_ZERO,
        ]

    cash_transactions_by_type = [
        BranchCashTransactionTypeSummaryOut(
            transaction_type=transaction_type,
            transaction_count=count,
            total_amount=amount,
        )
        for transaction_type, (count, amount) in cash_totals.items()
    ]
    verified_cash_count = sum(count for count, _ in cash_totals.values())
    cash_received_count = sum(
        count
        for transaction_type, (count, _) in cash_totals.items()
        if transaction_type != "withdrawal"
    )
    cash_received_amount = sum(
        (
            amount
            for transaction_type, (_, amount) in cash_totals.items()
            if transaction_type != "withdrawal"
        ),
        _MONEY_ZERO,
    )
    withdrawal_count, withdrawal_amount = cash_totals["withdrawal"]

    online_report = await get_online_transaction_report(
        db,
        staff,
        limit=1,
        offset=0,
        from_date=from_date,
        to_date=to_date,
        role_code=role_code,
        all_dates=all_dates,
        include_items=False,
        branch_override=branch,
    )
    online_transactions_by_type = [
        BranchOnlineReceivedTypeSummaryOut(
            transaction_type=summary.transaction_type,
            transaction_count=summary.credited_count,
            total_amount=summary.credited_amount,
        )
        for summary in online_report.transactions_by_type
    ]
    savings_to_fd_transfer_count, savings_to_fd_transfer_amount = transfer_totals(
        db,
        branch.id,
        from_date,
        to_date,
    )

    outflow_submitter = aliased(User)
    outflow_reviewer = aliased(User)
    outflow_query = (
        db.query(
            BranchBankOutflow,
            BranchBankTransaction.balance_after,
            outflow_submitter.full_name,
            outflow_reviewer.full_name,
        )
        .outerjoin(
            BranchBankTransaction,
            BranchBankTransaction.id == BranchBankOutflow.bank_transaction_id,
        )
        .join(
            outflow_submitter,
            outflow_submitter.id == BranchBankOutflow.submitted_by_user_id,
        )
        .outerjoin(
            outflow_reviewer,
            outflow_reviewer.id == BranchBankOutflow.reviewed_by_user_id,
        )
        .filter(BranchBankOutflow.branch_office_id == branch.id)
    )
    if from_date is not None:
        outflow_query = outflow_query.filter(
            BranchBankOutflow.business_date >= from_date,
        )
    if to_date is not None:
        outflow_query = outflow_query.filter(
            BranchBankOutflow.business_date <= to_date,
        )
    total_bank_outflow_count = outflow_query.filter(
        BranchBankOutflow.status == "approved"
    ).count()
    total_bank_outflow_amount = (
        outflow_query.filter(BranchBankOutflow.status == "approved")
        .with_entities(
            func.coalesce(func.sum(BranchBankOutflow.amount), 0)
        ).scalar()
    )
    pending_outflow_query = outflow_query.filter(
        BranchBankOutflow.status == "pending"
    )
    total_pending_bank_outflow_count = pending_outflow_query.count()
    total_pending_bank_outflow_amount = pending_outflow_query.with_entities(
        func.coalesce(func.sum(BranchBankOutflow.amount), 0)
    ).scalar()
    outflow_rows = (
        outflow_query.order_by(
            BranchBankOutflow.business_date.desc(),
            BranchBankOutflow.submitted_at.desc(),
            BranchBankOutflow.id.desc(),
        )
        .offset(outflow_offset)
        .limit(outflow_limit)
        .all()
    )
    bank_outflows = [
        BranchBankOutflowOut(
            id=outflow.id,
            bank_transaction_id=outflow.bank_transaction_id,
            transaction_type=outflow.transaction_type,
            amount=outflow.amount,
            status=outflow.status,
            destination_account_number=outflow.destination_account_number,
            utr_number=outflow.utr_number,
            payee_name=outflow.payee_name,
            description=outflow.description,
            business_date=outflow.business_date,
            submitted_by_user_id=outflow.submitted_by_user_id,
            submitted_by_name=submitted_by_name,
            submitted_at=outflow.submitted_at,
            reviewed_by_user_id=outflow.reviewed_by_user_id,
            reviewed_by_name=reviewed_by_name,
            reviewed_at=outflow.reviewed_at,
            review_note=outflow.review_note,
            bank_balance_after=balance_after,
            payment_proof_endpoint=(
                f"/branch-bank-balance/outflows/{outflow.id}/payment-proof"
                if outflow.payment_proof_key is not None
                else None
            ),
        )
        for outflow, balance_after, submitted_by_name, reviewed_by_name in outflow_rows
    ]

    credit_query = (
        db.query(BranchBankTransaction, User.full_name)
        .join(
            BranchBankAccount,
            BranchBankAccount.id == BranchBankTransaction.branch_bank_account_id,
        )
        .join(User, User.id == BranchBankTransaction.actor_user_id)
        .filter(
            BranchBankAccount.branch_office_id == branch.id,
            BranchBankTransaction.source_type == "super_admin_credit",
        )
    )
    if from_date is not None:
        credit_query = credit_query.filter(
            BranchBankTransaction.business_date >= from_date,
        )
    if to_date is not None:
        credit_query = credit_query.filter(
            BranchBankTransaction.business_date <= to_date,
        )
    total_super_admin_credit_count = credit_query.count()
    total_super_admin_credit_amount = (
        credit_query.with_entities(
            func.coalesce(func.sum(BranchBankTransaction.amount), 0)
        ).scalar()
    )
    credit_rows = (
        credit_query.order_by(
            BranchBankTransaction.business_date.desc(),
            BranchBankTransaction.created_at.desc(),
            BranchBankTransaction.id.desc(),
        )
        .offset(outflow_offset)
        .limit(outflow_limit)
        .all()
    )
    super_admin_credits = [
        BranchBankCreditOut(
            id=transaction.source_id,
            amount=transaction.amount,
            balance_after=transaction.balance_after,
            credited_by_user_id=transaction.actor_user_id,
            credited_by_name=credited_by_name,
            credited_at=transaction.created_at,
            note=transaction.note,
        )
        for transaction, credited_by_name in credit_rows
    ]

    return BranchCashDaySummaryOut(
        from_date=from_date,
        to_date=to_date,
        all_dates=all_dates,
        total_cash_days=len(cash_days),
        total_closed_cash_days=closed_days,
        total_not_closed_cash_days=len(cash_days) - closed_days,
        total_accountant_pending_days=status_counts.get(
            "awaiting_accountant",
            0,
        ),
        total_accountant_returned_days=sum(
            1
            for day in cash_days
            if day.status == "open" and day.closing_submitted_at is not None
        ),
        cash_days_not_closed=not_closed_days,
        total_verified_cash_transaction_count=verified_cash_count,
        total_cash_received_count=cash_received_count,
        total_cash_received_amount=cash_received_amount,
        total_cash_withdrawal_count=withdrawal_count,
        total_cash_withdrawal_amount=withdrawal_amount,
        net_cash_movement=cash_received_amount - withdrawal_amount,
        cash_transactions_by_type=cash_transactions_by_type,
        total_fixed_deposit_savings_transfer_count=savings_to_fd_transfer_count,
        total_fixed_deposit_savings_transfer_amount=savings_to_fd_transfer_amount,
        total_online_verified_transaction_count=online_report.total_credited_count,
        total_online_received_amount=online_report.total_credited_amount,
        online_transactions_by_type=online_transactions_by_type,
        total_received_count=(
            cash_received_count + online_report.total_credited_count
        ),
        total_received_amount=(
            cash_received_amount + online_report.total_credited_amount
        ),
        total_super_admin_credit_count=total_super_admin_credit_count,
        total_super_admin_credit_amount=Decimal(
            total_super_admin_credit_amount or 0
        ),
        super_admin_credits=super_admin_credits,
        super_admin_credit_limit=outflow_limit,
        super_admin_credit_offset=outflow_offset,
        total_bank_outflow_count=total_bank_outflow_count,
        total_bank_outflow_amount=Decimal(total_bank_outflow_amount or 0),
        total_pending_bank_outflow_count=total_pending_bank_outflow_count,
        total_pending_bank_outflow_amount=Decimal(
            total_pending_bank_outflow_amount or 0
        ),
        bank_outflows=bank_outflows,
        bank_outflow_limit=outflow_limit,
        bank_outflow_offset=outflow_offset,
        bank_balance_at_start=_bank_balance_at_start(
            db,
            branch.id,
            from_date,
        ),
        bank_balance_at_end=_bank_balance_at_end(
            db,
            branch.id,
            to_date,
        ),
    )
