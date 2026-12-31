from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.account_application import (
    FixedDepositAccountApplication,
    SavingsAccountApplication,
)
from app.models.deposit_scheme import DepositScheme
from app.models.fixed_deposit_account import FixedDepositAccount
from app.models.fixed_deposit_application_review import (
    FixedDepositApplicationReview,
)
from app.models.investment_enrollment import (
    InvestmentEnrollment,
    InvestmentEnrollmentReview,
)
from app.models.investment_scheme import InvestmentScheme
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.role import Role
from app.models.savings_account import SavingsAccount, SavingsCashApplicationReview
from app.models.savings_scheme import SavingsScheme
from app.models.share import Share
from app.models.share_workflow import ShareWorkflowReview
from app.models.user import User
from app.schemas.branch_accountant_online_transaction_report import (
    BranchAccountantOnlineTransactionReportOut,
    OnlineTransactionType,
    OnlineTransactionTypeSummaryOut,
)
from app.services.branch_accountant_online_transaction_details import (
    build_online_transaction_entries,
)
from app.services.fixed_deposit_online_transaction_details import (
    build_fixed_deposit_online_entries,
)
from app.services.object_storage_service import create_private_download_url


_BUSINESS_TIMEZONE = ZoneInfo("Asia/Kolkata")
_MONEY_ZERO = Decimal("0.00")
_TRANSACTION_TYPES: tuple[OnlineTransactionType, ...] = (
    "member_registration",
    "savings_opening",
    "share_purchase",
    "investment_enrollment",
    "fixed_deposit",
)


def _branch_for_staff(
    db: Session,
    staff: User,
    role_code: str,
) -> Office:
    role = db.get(Role, staff.role_id)
    if not role or role.code != role_code:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Role is not allowed")
    branch = db.get(Office, staff.office_id)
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


def _date_bounds_utc(
    from_date: date | None,
    to_date: date | None,
) -> tuple[datetime | None, datetime | None]:
    start = (
        datetime.combine(from_date, time.min, tzinfo=_BUSINESS_TIMEZONE)
        .astimezone(timezone.utc)
        .replace(tzinfo=None)
        if from_date
        else None
    )
    end = (
        datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=_BUSINESS_TIMEZONE)
        .astimezone(timezone.utc)
        .replace(tzinfo=None)
        if to_date
        else None
    )
    return start, end


def _within_range(query, column, start: datetime | None, end: datetime | None):
    if start is not None:
        query = query.filter(column >= start)
    if end is not None:
        query = query.filter(column < end)
    return query


def _application_reviews(
    db: Session,
    application_ids: list[int],
) -> dict[int, list[SavingsCashApplicationReview]]:
    if not application_ids:
        return {}
    grouped: dict[int, list[SavingsCashApplicationReview]] = {}
    for review in (
        db.query(SavingsCashApplicationReview)
        .filter(SavingsCashApplicationReview.application_id.in_(application_ids))
        .order_by(SavingsCashApplicationReview.id)
        .all()
    ):
        grouped.setdefault(review.application_id, []).append(review)
    return grouped


def _share_reviews(
    db: Session,
    share_ids: list[int],
) -> dict[int, list[ShareWorkflowReview]]:
    if not share_ids:
        return {}
    grouped: dict[int, list[ShareWorkflowReview]] = {}
    for review in (
        db.query(ShareWorkflowReview)
        .filter(ShareWorkflowReview.share_id.in_(share_ids))
        .order_by(ShareWorkflowReview.id)
        .all()
    ):
        grouped.setdefault(review.share_id, []).append(review)
    return grouped


def _investment_reviews(
    db: Session,
    enrollment_ids: list[int],
) -> dict[int, list[InvestmentEnrollmentReview]]:
    if not enrollment_ids:
        return {}
    grouped: dict[int, list[InvestmentEnrollmentReview]] = {}
    for review in (
        db.query(InvestmentEnrollmentReview)
        .filter(InvestmentEnrollmentReview.enrollment_id.in_(enrollment_ids))
        .order_by(InvestmentEnrollmentReview.id)
        .all()
    ):
        grouped.setdefault(review.enrollment_id, []).append(review)
    return grouped


def _fixed_deposit_reviews(
    db: Session,
    application_ids: list[int],
) -> dict[int, list[FixedDepositApplicationReview]]:
    if not application_ids:
        return {}
    grouped: dict[int, list[FixedDepositApplicationReview]] = {}
    for review in (
        db.query(FixedDepositApplicationReview)
        .filter(FixedDepositApplicationReview.application_id.in_(application_ids))
        .order_by(FixedDepositApplicationReview.id)
        .all()
    ):
        grouped.setdefault(review.application_id, []).append(review)
    return grouped


def _actor_names(db: Session, user_ids: set[int]) -> dict[int, str]:
    if not user_ids:
        return {}
    return {
        user.id: user.full_name
        for user in db.query(User).filter(User.id.in_(user_ids)).all()
    }


async def get_online_transaction_report(
    db: Session,
    staff: User | None,
    limit: int,
    offset: int,
    from_date: date | None,
    to_date: date | None,
    role_code: str = "BRANCH_ACCOUNTANT",
    all_dates: bool = False,
    include_items: bool = True,
    branch_override: Office | None = None,
) -> BranchAccountantOnlineTransactionReportOut:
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
    if branch_override is None and staff is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "A staff member or explicit branch is required for an online report",
        )
    branch = branch_override or _branch_for_staff(db, staff, role_code)
    start, end = _date_bounds_utc(from_date, to_date)

    registrations_query = db.query(MemberApplication).filter(
        MemberApplication.branch_office_id == branch.id,
        MemberApplication.payment_method == "online",
    )
    registrations = (
        _within_range(
            registrations_query,
            MemberApplication.created_at,
            start,
            end,
        )
        .order_by(MemberApplication.created_at.desc(), MemberApplication.id.desc())
        .all()
    )
    registration_ids = [application.id for application in registrations]
    registration_shares = (
        db.query(Share)
        .filter(
            Share.member_application_id.in_(registration_ids),
            Share.source_type == "registration",
            Share.payment_method == "ONLINE",
        )
        .all()
        if registration_ids
        else []
    )
    registration_share_by_member = {
        share.member_application_id: share for share in registration_shares
    }

    savings_query = db.query(
        SavingsAccountApplication,
        MemberApplication,
        SavingsScheme,
    ).join(
        MemberApplication,
        MemberApplication.id == SavingsAccountApplication.member_application_id,
    ).join(
        SavingsScheme,
        SavingsScheme.id == SavingsAccountApplication.scheme_id,
    ).filter(
        SavingsAccountApplication.branch_office_id == branch.id,
        SavingsAccountApplication.payment_method == "online",
    )
    savings_rows = (
        _within_range(
            savings_query,
            SavingsAccountApplication.created_at,
            start,
            end,
        )
        .order_by(
            SavingsAccountApplication.created_at.desc(),
            SavingsAccountApplication.id.desc(),
        )
        .all()
    )
    savings_ids = [application.id for application, _, _ in savings_rows]
    savings_reviews = _application_reviews(db, savings_ids)
    savings_accounts = (
        {
            account.application_id: account
            for account in db.query(SavingsAccount)
            .filter(SavingsAccount.application_id.in_(savings_ids))
            .all()
        }
        if savings_ids
        else {}
    )

    shares_query = db.query(Share, MemberApplication).join(
        MemberApplication,
        MemberApplication.id == Share.member_application_id,
    ).filter(
        MemberApplication.branch_office_id == branch.id,
        Share.source_type == "purchase",
        Share.payment_method == "ONLINE",
    )
    shares_rows = (
        _within_range(
            shares_query,
            Share.submitted_at,
            start.replace(tzinfo=timezone.utc) if start else None,
            end.replace(tzinfo=timezone.utc) if end else None,
        )
        .order_by(Share.submitted_at.desc(), Share.id.desc())
        .all()
    )
    share_ids = [share.id for share, _ in shares_rows]
    share_reviews = _share_reviews(db, share_ids)

    investment_query = db.query(
        InvestmentEnrollment,
        MemberApplication,
        InvestmentScheme,
    ).join(
        MemberApplication,
        MemberApplication.id == InvestmentEnrollment.member_application_id,
    ).join(
        InvestmentScheme,
        InvestmentScheme.id == InvestmentEnrollment.scheme_id,
    ).filter(
        InvestmentEnrollment.branch_office_id == branch.id,
        InvestmentEnrollment.payment_method == "online",
    )
    investment_rows = (
        _within_range(
            investment_query,
            InvestmentEnrollment.created_at,
            start,
            end,
        )
        .order_by(
            InvestmentEnrollment.created_at.desc(),
            InvestmentEnrollment.id.desc(),
        )
        .all()
    )
    investment_ids = [enrollment.id for enrollment, _, _ in investment_rows]
    investment_reviews = _investment_reviews(db, investment_ids)

    fixed_deposit_query = db.query(
        FixedDepositAccountApplication,
        MemberApplication,
        DepositScheme,
    ).join(
        MemberApplication,
        MemberApplication.id == FixedDepositAccountApplication.member_application_id,
    ).join(
        DepositScheme,
        DepositScheme.id == FixedDepositAccountApplication.scheme_id,
    ).filter(
        FixedDepositAccountApplication.branch_office_id == branch.id,
        FixedDepositAccountApplication.payment_method.in_(("online", "cheque")),
    )
    fixed_deposit_rows = (
        _within_range(
            fixed_deposit_query,
            FixedDepositAccountApplication.created_at,
            start,
            end,
        )
        .order_by(
            FixedDepositAccountApplication.created_at.desc(),
            FixedDepositAccountApplication.id.desc(),
        )
        .all()
    )
    fixed_deposit_ids = [application.id for application, _, _ in fixed_deposit_rows]
    fixed_deposit_reviews = _fixed_deposit_reviews(db, fixed_deposit_ids)
    fixed_deposit_accounts = (
        {
            account.application_id: account
            for account in db.query(FixedDepositAccount)
            .filter(FixedDepositAccount.application_id.in_(fixed_deposit_ids))
            .all()
        }
        if fixed_deposit_ids
        else {}
    )

    actors = {
        review.reviewed_by_user_id
        for reviews in savings_reviews.values()
        for review in reviews
    }
    actors.update(
        review.reviewed_by_user_id
        for reviews in share_reviews.values()
        for review in reviews
    )
    actors.update(
        review.reviewed_by_user_id
        for reviews in investment_reviews.values()
        for review in reviews
    )
    actors.update(
        review.reviewed_by_user_id
        for reviews in fixed_deposit_reviews.values()
        for review in reviews
    )
    actors.update(
        user_id
        for application in registrations
        for user_id in (
            application.payment_reviewed_by,
            application.district_verified_by_user_id,
            application.approved_by,
        )
        if user_id is not None
    )
    actor_names = _actor_names(db, actors)

    entries = build_online_transaction_entries(
        registrations,
        registration_share_by_member,
        savings_rows,
        savings_reviews,
        savings_accounts,
        shares_rows,
        share_reviews,
        actor_names,
        investment_rows,
        investment_reviews,
    )
    entries.extend(
        build_fixed_deposit_online_entries(
            fixed_deposit_rows,
            fixed_deposit_reviews,
            fixed_deposit_accounts,
            actor_names,
        )
    )

    entries.sort(
        key=lambda entry: (entry[0].submitted_at, entry[0].application_code),
        reverse=True,
    )
    totals = {
        transaction_type: {
            "count": 0,
            "submitted_amount": _MONEY_ZERO,
            "credited_count": 0,
            "credited_amount": _MONEY_ZERO,
            "pending_count": 0,
            "not_credited_count": 0,
        }
        for transaction_type in _TRANSACTION_TYPES
    }
    for item, _ in entries:
        summary = totals[item.transaction_type]
        summary["count"] += 1
        summary["submitted_amount"] += item.amount
        if item.credit_status == "credited":
            summary["credited_count"] += 1
            summary["credited_amount"] += item.amount
        elif item.credit_status == "pending":
            summary["pending_count"] += 1
        else:
            summary["not_credited_count"] += 1

    page = entries[offset : offset + limit] if include_items else []
    items = []
    for item, proof_key in page:
        if proof_key:
            item.payment_proof_url = await create_private_download_url(
                proof_key,
                expires_in=300,
            )
        items.append(item)

    summaries = [
        OnlineTransactionTypeSummaryOut(
            transaction_type=transaction_type,
            transaction_count=values["count"],
            submitted_amount=values["submitted_amount"],
            credited_count=values["credited_count"],
            credited_amount=values["credited_amount"],
            pending_count=values["pending_count"],
            not_credited_count=values["not_credited_count"],
        )
        for transaction_type, values in totals.items()
    ]
    return BranchAccountantOnlineTransactionReportOut(
        from_date=from_date,
        to_date=to_date,
        all_dates=all_dates or (from_date is None and to_date is None),
        total_transactions=len(entries),
        total_submitted_amount=sum(
            (values["submitted_amount"] for values in totals.values()),
            _MONEY_ZERO,
        ),
        total_credited_count=sum(
            values["credited_count"] for values in totals.values()
        ),
        total_credited_amount=sum(
            (values["credited_amount"] for values in totals.values()),
            _MONEY_ZERO,
        ),
        total_pending_count=sum(values["pending_count"] for values in totals.values()),
        total_not_credited_count=sum(
            values["not_credited_count"] for values in totals.values()
        ),
        transactions_by_type=summaries,
        items=items,
        limit=limit,
        offset=offset,
    )
