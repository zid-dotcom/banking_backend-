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
from app.models.investment_enrollment import InvestmentEnrollment
from app.models.investment_scheme import InvestmentScheme
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.role import Role
from app.models.user import User
from app.schemas.branch_cash_day import (
    BranchCashDayAuditOut,
    BranchCashDayOut,
    BranchCashTransactionOut,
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
        .filter(
            BranchCashTransaction.cash_day_id == cash_day_id,
            BranchCashTransaction.transaction_type == "investment_payment",
        )
        .order_by(BranchCashTransaction.submitted_at, BranchCashTransaction.id)
        .all()
    )


def _verified_investment_collections(
    db: Session,
    cash_day_id: int,
) -> Decimal:
    total = _MONEY_ZERO
    for transaction in _transactions(db, cash_day_id):
        if (
            transaction.status == "verified"
            and transaction.transaction_type == "investment_payment"
        ):
            total += transaction.amount
    return total


def _transaction_out(
    db: Session,
    transaction: BranchCashTransaction,
) -> BranchCashTransactionOut:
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
    return BranchCashTransactionOut(
        id=transaction.id,
        transaction_code=transaction.transaction_code,
        investment_application_code=enrollment.application_code,
        member_code=member.member_code,
        member_name=member.full_name,
        scheme_code=scheme.code,
        scheme_name=scheme.name,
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
    )


def _day_out(db: Session, cash_day: BranchCashDay) -> BranchCashDayOut:
    branch = db.get(Office, cash_day.branch_office_id)
    if not branch:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Cash-day record references a missing branch",
        )
    investment_collections = _verified_investment_collections(db, cash_day.id)
    expected_closing = (
        cash_day.opening_amount + investment_collections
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
    return BranchCashDayOut(
        id=cash_day.id,
        branch_code=branch.code,
        branch_name=branch.name,
        business_date=cash_day.business_date,
        status=cash_day.status,
        opening_amount=cash_day.opening_amount,
        opening_submitted_by_user_id=cash_day.opening_submitted_by_user_id,
        opening_submitted_at=cash_day.opening_submitted_at,
        opening_accepted_by_user_id=cash_day.opening_accepted_by_user_id,
        opening_accepted_at=cash_day.opening_accepted_at,
        total_investment_collections=investment_collections,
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
            for transaction in _transactions(db, cash_day.id)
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
