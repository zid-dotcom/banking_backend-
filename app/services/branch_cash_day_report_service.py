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
    BranchBankTransactionOut,
)
from app.schemas.branch_cash_day import (
    BranchCashDayReportOut,
    BranchCashTransactionTypeSummaryOut,
)
from app.services.branch_cash_day_common import _branch_for_user, _day_out
from app.services.fixed_deposit_savings_transfer_service import (
    list_transfer_entries,
    transfer_totals,
)


def get_cash_day_report(
    db: Session,
    staff: User | None,
    role_code: str,
    limit: int,
    offset: int,
    from_date: date | None,
    to_date: date | None,
    all_dates: bool = False,
    branch_override: Office | None = None,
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
    if branch_override is None:
        if staff is None:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "A staff member or explicit branch is required for a cash-day report",
            )
        branch = _branch_for_user(db, staff, role_code)
    else:
        branch = branch_override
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
        "fixed_deposit_payment",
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
    transfer_count, transfer_amount = transfer_totals(
        db,
        branch.id,
        from_date,
        to_date,
    )
    _, transfer_entries = list_transfer_entries(
        db,
        branch.id,
        from_date,
        to_date,
        limit,
        offset,
    )

    bank_account = (
        db.query(BranchBankAccount)
        .filter(BranchBankAccount.branch_office_id == branch.id)
        .first()
    )
    bank_transaction_query = (
        db.query(BranchBankTransaction, User.full_name)
        .join(User, User.id == BranchBankTransaction.actor_user_id)
        .filter(
            BranchBankTransaction.branch_bank_account_id
            == (bank_account.id if bank_account else -1)
        )
    )
    bank_range_filters = []
    if from_date is not None:
        bank_range_filters.append(
            BranchBankTransaction.business_date >= from_date
        )
    if to_date is not None:
        bank_range_filters.append(
            BranchBankTransaction.business_date <= to_date
        )
    filtered_bank_query = bank_transaction_query.filter(*bank_range_filters)
    total_bank_transactions = filtered_bank_query.count()
    total_bank_credits = (
        filtered_bank_query.filter(BranchBankTransaction.direction == "credit")
        .with_entities(func.coalesce(func.sum(BranchBankTransaction.amount), 0))
        .scalar()
    )
    super_admin_credit_query = filtered_bank_query.filter(
        BranchBankTransaction.source_type == "super_admin_credit"
    )
    total_super_admin_credit_count = super_admin_credit_query.count()
    total_super_admin_credit_amount = (
        super_admin_credit_query.with_entities(
            func.coalesce(func.sum(BranchBankTransaction.amount), 0)
        ).scalar()
    )
    super_admin_credit_rows = (
        super_admin_credit_query.order_by(
            BranchBankTransaction.business_date.desc(),
            BranchBankTransaction.created_at.desc(),
            BranchBankTransaction.id.desc(),
        )
        .offset(offset)
        .limit(limit)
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
        for transaction, credited_by_name in super_admin_credit_rows
    ]
    total_bank_debits = (
        filtered_bank_query.filter(BranchBankTransaction.direction == "debit")
        .with_entities(func.coalesce(func.sum(BranchBankTransaction.amount), 0))
        .scalar()
    )
    bank_rows = (
        filtered_bank_query.order_by(
            BranchBankTransaction.business_date.desc(),
            BranchBankTransaction.created_at.desc(),
            BranchBankTransaction.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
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
            BranchBankOutflow.business_date >= from_date
        )
    if to_date is not None:
        outflow_query = outflow_query.filter(
            BranchBankOutflow.business_date <= to_date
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
        .offset(offset)
        .limit(limit)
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

    def bank_balance_as_of(end_date: date | None) -> Decimal:
        if end_date is None:
            return bank_account.balance if bank_account is not None else Decimal("0.00")
        query = db.query(BranchBankTransaction).filter(
            BranchBankTransaction.branch_bank_account_id
            == (bank_account.id if bank_account else -1),
            BranchBankTransaction.business_date <= end_date,
        )
        transaction = query.order_by(
            BranchBankTransaction.business_date.desc(),
            BranchBankTransaction.created_at.desc(),
            BranchBankTransaction.id.desc(),
        ).first()
        return (
            transaction.balance_after
            if transaction is not None
            else Decimal("0.00")
        )

    if from_date is not None:
        before_range = db.query(BranchBankTransaction).filter(
            BranchBankTransaction.branch_bank_account_id
            == (bank_account.id if bank_account else -1),
            BranchBankTransaction.business_date < from_date,
        )
        previous_bank_transaction = before_range.order_by(
            BranchBankTransaction.business_date.desc(),
            BranchBankTransaction.created_at.desc(),
            BranchBankTransaction.id.desc(),
        ).first()
        bank_balance_at_start = (
            previous_bank_transaction.balance_after
            if previous_bank_transaction is not None
            else Decimal("0.00")
        )
    else:
        bank_balance_at_start = Decimal("0.00")
    bank_balance_at_end = bank_balance_as_of(to_date)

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
        bank_balance_at_start=bank_balance_at_start,
        bank_balance_at_end=bank_balance_at_end,
        total_bank_credits=Decimal(total_bank_credits or 0),
        total_super_admin_credit_count=total_super_admin_credit_count,
        total_super_admin_credit_amount=Decimal(
            total_super_admin_credit_amount or 0
        ),
        super_admin_credits=super_admin_credits,
        super_admin_credit_limit=limit,
        super_admin_credit_offset=offset,
        total_bank_debits=Decimal(total_bank_debits or 0),
        total_bank_transactions=total_bank_transactions,
        bank_transactions=[
            BranchBankTransactionOut(
                id=transaction.id,
                cash_day_id=transaction.cash_day_id,
                transaction_type=transaction.transaction_type,
                direction=transaction.direction,
                amount=transaction.amount,
                balance_after=transaction.balance_after,
                business_date=transaction.business_date,
                actor_user_id=transaction.actor_user_id,
                actor_name=actor_name,
                occurred_at=transaction.created_at,
                note=transaction.note,
            )
            for transaction, actor_name in bank_rows
        ],
        bank_transaction_limit=limit,
        bank_transaction_offset=offset,
        total_bank_outflow_count=total_bank_outflow_count,
        total_bank_outflow_amount=Decimal(total_bank_outflow_amount or 0),
        total_pending_bank_outflow_count=total_pending_bank_outflow_count,
        total_pending_bank_outflow_amount=Decimal(
            total_pending_bank_outflow_amount or 0
        ),
        bank_outflows=bank_outflows,
        bank_outflow_limit=limit,
        bank_outflow_offset=offset,
        transactions_by_type=transactions_by_type,
        total_fixed_deposit_savings_transfer_count=transfer_count,
        total_fixed_deposit_savings_transfer_amount=transfer_amount,
        fixed_deposit_savings_transfer_entries=transfer_entries,
        fixed_deposit_savings_transfer_limit=limit,
        fixed_deposit_savings_transfer_offset=offset,
        items=[_day_out(db, day) for day in days],
        limit=limit,
        offset=offset,
    )
