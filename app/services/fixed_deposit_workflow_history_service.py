from datetime import date, datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.account_application import FixedDepositAccountApplication
from app.models.deposit_scheme import DepositScheme
from app.models.fixed_deposit_account import FixedDepositAccount
from app.models.fixed_deposit_application_review import (
    FixedDepositApplicationReview,
)
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.user import User
from app.schemas.savings_cash_workflow import (
    CashWorkflowApplicationType,
    CashWorkflowHistoryOut,
    SavingsCashActorOut,
)
from app.services.fixed_deposit_cash_workflow_service import (
    _reviews_out,
    _workflow_stage,
)
from app.services.staff_workflow_history_service import (
    history_date_bounds,
    list_branch_cash_workflow_history,
)
from app.services.savings_cash_workflow_service import _branch_for_staff


def _activity_at_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _payment_status(
    application: FixedDepositAccountApplication,
    reviews: list[FixedDepositApplicationReview],
) -> str:
    if application.application_status == "rejected":
        return "rejected"
    for review in reversed(reviews):
        if review.stage == "cashier":
            return (
                "cash_received"
                if review.decision == "received"
                else "cash_not_received"
            )
        if review.stage == "accountant":
            return (
                "cash_approved"
                if review.decision == "approved"
                else "cash_not_approved"
            )
        if review.stage == "manager":
            return review.decision
    return "cash_pending_cashier"


def list_fixed_deposit_workflow_history(
    db: Session,
    user: User,
    role_code: str,
    limit: int,
    from_date: date | None,
    to_date: date | None,
    all_dates: bool,
) -> list[CashWorkflowHistoryOut]:
    branch = _branch_for_staff(db, user, role_code)
    stage_by_role = {
        "CASHIER": "cashier",
        "BRANCH_ACCOUNTANT": "accountant",
        "BRANCH_MANAGER": "manager",
    }
    stage = stage_by_role.get(role_code)
    if stage is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Role {role_code} cannot access Fixed Deposit workflow history",
        )
    start_at, end_at = history_date_bounds(from_date, to_date, all_dates)
    activity_query = (
        db.query(
            FixedDepositApplicationReview.application_id,
            func.max(FixedDepositApplicationReview.reviewed_at).label("activity_at"),
        )
        .join(
            FixedDepositAccountApplication,
            FixedDepositAccountApplication.id
            == FixedDepositApplicationReview.application_id,
        )
        .filter(
            FixedDepositAccountApplication.branch_office_id == branch.id,
            FixedDepositAccountApplication.payment_method == "cash",
            FixedDepositApplicationReview.reviewed_by_user_id == user.id,
            FixedDepositApplicationReview.stage == stage,
        )
    )
    if start_at is not None:
        activity_query = activity_query.filter(
            FixedDepositApplicationReview.reviewed_at >= start_at
        )
    if end_at is not None:
        activity_query = activity_query.filter(
            FixedDepositApplicationReview.reviewed_at < end_at
        )
    activity_rows = (
        activity_query
        .group_by(FixedDepositApplicationReview.application_id)
        .order_by(func.max(FixedDepositApplicationReview.reviewed_at).desc())
        .limit(limit)
        .all()
    )
    activity_at_by_id = {
        application_id: activity_at
        for application_id, activity_at in activity_rows
    }
    if not activity_at_by_id:
        return []

    applications = (
        db.query(FixedDepositAccountApplication)
        .filter(FixedDepositAccountApplication.id.in_(activity_at_by_id))
        .all()
    )
    reviews = (
        db.query(FixedDepositApplicationReview)
        .filter(
            FixedDepositApplicationReview.application_id.in_(activity_at_by_id)
        )
        .order_by(FixedDepositApplicationReview.id)
        .all()
    )
    reviews_by_application: dict[int, list[FixedDepositApplicationReview]] = {}
    for review in reviews:
        reviews_by_application.setdefault(review.application_id, []).append(review)

    actor_cache: dict[int, SavingsCashActorOut] = {}
    history = []
    for application in applications:
        member = db.get(MemberApplication, application.member_application_id)
        scheme = db.get(DepositScheme, application.scheme_id)
        application_branch = db.get(Office, application.branch_office_id)
        if not member or not scheme or not application_branch:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Fixed Deposit history references a missing member, scheme, or branch",
            )
        application_reviews = reviews_by_application.get(application.id, [])
        account = (
            db.query(FixedDepositAccount)
            .filter(FixedDepositAccount.application_id == application.id)
            .first()
        )
        workflow_audit = _reviews_out(
            db,
            application,
            application_reviews,
            actor_cache,
        )
        if not workflow_audit:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Fixed Deposit history has no submission audit",
            )
        history.append(
            CashWorkflowHistoryOut(
                application_type="fixed_deposit",
                application_code=application.application_code,
                branch_code=application_branch.code,
                branch_name=application_branch.name,
                activity_at=_activity_at_utc(activity_at_by_id[application.id]),
                member_code=member.member_code,
                member_name=member.full_name,
                payment_method=application.payment_method or "cash",
                amount=application.deposit_amount,
                amount_type="fixed_deposit",
                payment_status=_payment_status(application, application_reviews),
                application_status=application.application_status,
                workflow_stage=_workflow_stage(application, application_reviews),
                submitted_by=workflow_audit[0].reviewed_by,
                workflow_audit=workflow_audit,
                account_number=account.account_number if account else None,
                scheme_code=scheme.code,
                scheme_name=scheme.name,
                interest_payout_frequency=scheme.interest_payout_frequency,
                auto_renewal_requested=application.auto_renewal_requested,
                created_at=application.created_at,
            )
        )
    return history


def list_branch_cash_workflow_history_with_fixed_deposits(
    db: Session,
    user: User,
    role_code: str,
    limit: int,
    offset: int,
    from_date: date | None,
    to_date: date | None,
    all_dates: bool,
    application_type: CashWorkflowApplicationType | None,
) -> list[CashWorkflowHistoryOut]:
    candidate_count = limit + offset
    history = []
    if application_type != "fixed_deposit":
        history = list_branch_cash_workflow_history(
            db,
            user,
            role_code,
            candidate_count,
            0,
            from_date,
            to_date,
            all_dates,
            application_type=application_type,
        )
    if application_type in (None, "fixed_deposit"):
        history.extend(
            list_fixed_deposit_workflow_history(
                db,
                user,
                role_code,
                candidate_count,
                from_date,
                to_date,
                all_dates,
            )
        )
    history.sort(key=lambda item: item.activity_at, reverse=True)
    return history[offset : offset + limit]
