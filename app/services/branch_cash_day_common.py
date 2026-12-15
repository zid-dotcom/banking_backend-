import logging
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.branch_cash_day import (
    BranchCashDay,
    BranchCashDayAudit,
    BranchCashTransaction,
)
from app.models.account_application import SavingsAccountApplication
from app.models.investment_enrollment import InvestmentEnrollment
from app.models.investment_scheme import InvestmentScheme
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.role import Role
from app.models.savings_account import SavingsAccount
from app.models.savings_scheme import SavingsScheme
from app.models.share import Share
from app.models.user import User
from app.schemas.branch_cash_day import (
    BranchCashDayAuditOut,
    BranchCashDayOut,
    BranchCashDayReportOut,
    BranchCashTransactionOut,
    BranchCashTransactionTypeSummaryOut,
)

logger = logging.getLogger(__name__)
_BUSINESS_TIMEZONE = ZoneInfo("Asia/Kolkata")
_MONEY_ZERO = Decimal("0.00")


def _business_today() -> date:
    return datetime.now(_BUSINESS_TIMEZONE).date()


def _branch_for_user(db: Session, user: User, role_code: str) -> Office:
    role = db.get(Role, user.role_id)
    if not role or role.code != role_code:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Role is not allowed")
    branch = db.get(Office, user.office_id)
    if (
        not branch
        or branch.office_type != "branch"
        or not is_office_active(db, branch.id)
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to an active branch",
        )
    return branch


def _actor_name(db: Session, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Cash-day record references a missing user",
        )
    return user.full_name


def _actor_role(db: Session, user_id: int) -> str:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Cash-day audit references a missing user",
        )
    role = db.get(Role, user.role_id)
    if not role:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Cash-day audit references a user without a role",
        )
    return role.code


def _add_audit(
    db: Session,
    cash_day: BranchCashDay,
    actor: User,
    event_type: str,
    note: str | None = None,
    transaction: BranchCashTransaction | None = None,
) -> None:
    db.add(
        BranchCashDayAudit(
            cash_day_id=cash_day.id,
            transaction_id=transaction.id if transaction else None,
            event_type=event_type,
            actor_user_id=actor.id,
            occurred_at=datetime.utcnow(),
            note=note.strip() if note and note.strip() else None,
        )
    )


def _transactions(db: Session, cash_day_id: int) -> list[BranchCashTransaction]:
    return (
        db.query(BranchCashTransaction)
        .filter(BranchCashTransaction.cash_day_id == cash_day_id)
        .order_by(BranchCashTransaction.submitted_at, BranchCashTransaction.id)
        .all()
    )


def _verified_totals(
    db: Session,
    cash_day_id: int,
) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal]:
    investment_collections = _MONEY_ZERO
    savings_deposits = _MONEY_ZERO
    savings_withdrawals = _MONEY_ZERO
    member_registration_payments = _MONEY_ZERO
    share_purchase_payments = _MONEY_ZERO
    for transaction in _transactions(db, cash_day_id):
        if transaction.status != "verified":
            continue
        if transaction.transaction_type in {
            "investment_payment",
            "investment_enrollment_payment",
        }:
            investment_collections += transaction.amount
        elif transaction.transaction_type in {"deposit", "savings_opening_payment"}:
            savings_deposits += transaction.amount
        elif transaction.transaction_type == "withdrawal":
            savings_withdrawals += transaction.amount
        elif transaction.transaction_type == "member_registration_payment":
            member_registration_payments += transaction.amount
        elif transaction.transaction_type == "share_purchase_payment":
            share_purchase_payments += transaction.amount
    return (
        investment_collections,
        savings_deposits,
        savings_withdrawals,
        member_registration_payments,
        share_purchase_payments,
    )


def _transaction_type_summaries(
    transactions: list[BranchCashTransaction],
) -> tuple[
    list[BranchCashTransactionTypeSummaryOut],
    int,
    int,
    Decimal,
    int,
    Decimal,
]:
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
        transaction_type: [0, _MONEY_ZERO]
        for transaction_type in transaction_types
    }
    for transaction in transactions:
        if transaction.status != "verified":
            continue
        totals[transaction.transaction_type][0] += 1
        totals[transaction.transaction_type][1] += transaction.amount

    summaries = [
        BranchCashTransactionTypeSummaryOut(
            transaction_type=transaction_type,
            transaction_count=count,
            total_amount=amount,
        )
        for transaction_type, (count, amount) in totals.items()
    ]
    received_count = sum(
        count
        for transaction_type, (count, _) in totals.items()
        if transaction_type != "withdrawal"
    )
    received_amount = sum(
        (
            amount
            for transaction_type, (_, amount) in totals.items()
            if transaction_type != "withdrawal"
        ),
        _MONEY_ZERO,
    )
    withdrawal_count, withdrawal_amount = totals["withdrawal"]
    return (
        summaries,
        sum(count for count, _ in totals.values()),
        received_count,
        received_amount,
        withdrawal_count,
        withdrawal_amount,
    )


def _transaction_out(
    db: Session,
    transaction: BranchCashTransaction,
) -> BranchCashTransactionOut:
    application_code = None
    registration_application_code = None
    savings_application_code = None
    share_number = None
    account_number = None
    scheme_code = None
    scheme_name = None
    if transaction.transaction_type in {
        "investment_payment",
        "investment_enrollment_payment",
    }:
        enrollment = db.get(
            InvestmentEnrollment,
            transaction.investment_enrollment_id,
        )
        if not enrollment:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references a missing investment enrollment",
            )
        member = db.get(MemberApplication, enrollment.member_application_id)
        scheme = db.get(InvestmentScheme, enrollment.scheme_id)
        if not member or not member.member_code or not scheme:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references incomplete investment details",
            )
        application_code = enrollment.application_code
        scheme_code = scheme.code
        scheme_name = scheme.name
    elif transaction.transaction_type in {"deposit", "withdrawal"}:
        account = db.get(SavingsAccount, transaction.savings_account_id)
        if not account:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references a missing Savings account",
            )
        member = db.get(MemberApplication, account.member_application_id)
        scheme = db.get(SavingsScheme, account.scheme_id)
        if not member or not member.member_code or not scheme:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references incomplete Savings account details",
            )
        account_number = account.account_number
        scheme_code = scheme.code
        scheme_name = scheme.name
    elif transaction.transaction_type == "member_registration_payment":
        member = db.get(MemberApplication, transaction.member_application_id)
        if not member:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references a missing member application",
            )
        registration_application_code = member.application_code
    elif transaction.transaction_type == "share_purchase_payment":
        share = db.get(Share, transaction.share_id)
        if not share:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references a missing share purchase",
            )
        member = db.get(MemberApplication, share.member_application_id)
        if not member:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Share purchase references a missing member application",
            )
        share_number = share.share_number
    else:
        application = db.get(
            SavingsAccountApplication,
            transaction.savings_application_id,
        )
        if not application:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references a missing Savings application",
            )
        member = db.get(MemberApplication, application.member_application_id)
        scheme = db.get(SavingsScheme, application.scheme_id)
        if not member or not scheme:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings application references incomplete member or scheme details",
            )
        savings_application_code = application.application_code
        scheme_code = scheme.code
        scheme_name = scheme.name
    return BranchCashTransactionOut(
        id=transaction.id,
        transaction_code=transaction.transaction_code,
        investment_application_code=application_code,
        member_registration_application_code=registration_application_code,
        share_number=share_number,
        savings_application_code=savings_application_code,
        savings_account_number=account_number,
        member_code=member.member_code,
        member_name=member.full_name,
        scheme_code=scheme_code,
        scheme_name=scheme_name,
        transaction_type=transaction.transaction_type,
        amount=transaction.amount,
        source_type=transaction.source_type,
        status=transaction.status,
        reference=transaction.reference,
        note=transaction.note,
        submitted_by_user_id=transaction.submitted_by_user_id,
        submitted_by_name=_actor_name(db, transaction.submitted_by_user_id) or "",
        submitted_at=transaction.submitted_at,
        reviewed_by_user_id=transaction.reviewed_by_user_id,
        reviewed_by_name=_actor_name(db, transaction.reviewed_by_user_id),
        reviewed_at=transaction.reviewed_at,
        balance_after=transaction.balance_after,
    )


def _day_out(db: Session, cash_day: BranchCashDay) -> BranchCashDayOut:
    branch = db.get(Office, cash_day.branch_office_id)
    if not branch:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Cash-day record references a missing branch",
        )
    transactions = _transactions(db, cash_day.id)
    (
        investment_collections,
        savings_deposits,
        savings_withdrawals,
        member_registration_payments,
        share_purchase_payments,
    ) = _verified_totals(db, cash_day.id)
    (
        transaction_summaries,
        total_verified_transactions,
        total_cash_received_count,
        total_cash_received_amount,
        total_cash_withdrawal_count,
        total_cash_withdrawal_amount,
    ) = _transaction_type_summaries(transactions)
    expected_closing = (
        cash_day.opening_amount
        + investment_collections
        + savings_deposits
        + member_registration_payments
        + share_purchase_payments
        - savings_withdrawals
        if cash_day.opening_amount is not None
        and cash_day.status != "holiday"
        else None
    )
    audits = (
        db.query(BranchCashDayAudit)
        .filter(BranchCashDayAudit.cash_day_id == cash_day.id)
        .order_by(BranchCashDayAudit.id)
        .all()
    )
    if cash_day.status == "open" and cash_day.closing_submitted_at is not None:
        accountant_approval_status = "returned_for_correction"
    else:
        accountant_approval_status = {
            "holiday": "not_applicable",
            "awaiting_accountant": "pending",
            "approved": "approved",
        }.get(cash_day.status, "not_submitted")
    return BranchCashDayOut(
        id=cash_day.id,
        branch_code=branch.code,
        branch_name=branch.name,
        business_date=cash_day.business_date,
        status=cash_day.status,
        accountant_approval_status=accountant_approval_status,
        opening_amount=cash_day.opening_amount,
        opening_submitted_by_user_id=cash_day.opening_submitted_by_user_id,
        opening_submitted_at=cash_day.opening_submitted_at,
        opening_accepted_by_user_id=cash_day.opening_accepted_by_user_id,
        opening_accepted_at=cash_day.opening_accepted_at,
        total_investment_collections=investment_collections,
        total_savings_deposits=savings_deposits,
        total_savings_withdrawals=savings_withdrawals,
        total_member_registration_payments=member_registration_payments,
        total_share_purchase_payments=share_purchase_payments,
        total_verified_transactions=total_verified_transactions,
        total_cash_received_count=total_cash_received_count,
        total_cash_received_amount=total_cash_received_amount,
        total_cash_withdrawal_count=total_cash_withdrawal_count,
        total_cash_withdrawal_amount=total_cash_withdrawal_amount,
        net_cash_movement=(
            total_cash_received_amount - total_cash_withdrawal_amount
        ),
        transactions_by_type=transaction_summaries,
        expected_closing_amount=expected_closing,
        closing_amount=cash_day.closing_amount,
        closing_difference=(
            cash_day.closing_amount - expected_closing
            if cash_day.closing_amount is not None and expected_closing is not None
            else None
        ),
        closing_submitted_by_user_id=cash_day.closing_submitted_by_user_id,
        closing_submitted_at=cash_day.closing_submitted_at,
        closing_approved_by_user_id=cash_day.closing_approved_by_user_id,
        closing_approved_at=cash_day.closing_approved_at,
        holiday_reason=cash_day.holiday_reason,
        transactions=[
            _transaction_out(db, transaction)
            for transaction in transactions
        ],
        workflow_audit=[
            BranchCashDayAuditOut(
                event_type=audit.event_type,
                actor_user_id=audit.actor_user_id,
                actor_name=_actor_name(db, audit.actor_user_id) or "",
                actor_role=_actor_role(db, audit.actor_user_id),
                occurred_at=audit.occurred_at,
                transaction_id=audit.transaction_id,
                note=audit.note,
            )
            for audit in audits
        ],
        created_at=cash_day.created_at,
    )


def _get_day(
    db: Session,
    cash_day_id: int,
    branch_id: int,
    *,
    for_update: bool = False,
) -> BranchCashDay:
    query = db.query(BranchCashDay).filter(
        BranchCashDay.id == cash_day_id,
        BranchCashDay.branch_office_id == branch_id,
    )
    if for_update:
        query = query.with_for_update()
    cash_day = query.first()
    if cash_day is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cash day not found")
    return cash_day
def _commit(db: Session, message: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cash-day operation conflicts with the current record state; refresh and retry",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception(message)
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            message,
        ) from exc


def _open_day_for_branch(
    db: Session,
    cash_day_id: int,
    branch_id: int,
    *,
    for_update: bool = False,
    require_today: bool = True,
) -> BranchCashDay:
    cash_day = _get_day(db, cash_day_id, branch_id, for_update=for_update)
    if cash_day.status != "open" or (
        require_today and cash_day.business_date != _business_today()
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Transactions are allowed only on an open cash day",
        )
    return cash_day
