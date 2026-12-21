"""Staff workflow history across member registrations, Savings, and shares."""

from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.models.account_application import SavingsAccountApplication
from app.models.investment_enrollment import (
    InvestmentEnrollment,
    InvestmentEnrollmentReview,
)
from app.models.investment_scheme import InvestmentScheme
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.share import Share
from app.models.share_workflow import ShareWorkflowReview
from app.models.savings_account import (
    SavingsAccount,
    SavingsAccountTransaction,
    SavingsCashApplicationReview,
)
from app.models.user import User
from app.schemas.savings_cash_workflow import (
    CashWorkflowApplicationType,
    CashWorkflowHistoryOut,
    DistrictWorkflowApplicationType,
    SavingsCashActorOut,
    SavingsCashReviewOut,
)
from app.services.savings_cash_workflow_service import (
    _actor_out,
    _branch_for_staff,
    _district_for_staff,
    _reviews_out,
    _savings_payment_status,
    _workflow_stage,
)
from app.services.share_online_workflow_service import (
    _online_stage as _online_share_stage,
)
from app.services.share_workflow_service import _workflow_stage as _cash_share_stage
from app.services.investment_enrollment_service import (
    _workflow_stage as _investment_enrollment_stage,
)

_BUSINESS_TIMEZONE = ZoneInfo("Asia/Kolkata")


def _activity_at_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _member_review_history(
    db: Session,
    application: MemberApplication,
    actor_cache: dict[int, SavingsCashActorOut],
) -> list[SavingsCashReviewOut]:
    steps: list[SavingsCashReviewOut] = []

    def add_step(
        stage: str,
        decision: str,
        user_id: int | None,
        reviewed_at: datetime | None,
        note: str | None = None,
    ) -> None:
        if user_id is None or reviewed_at is None:
            return
        actor = _actor_out(db, user_id, actor_cache)
        if actor is not None:
            steps.append(
                SavingsCashReviewOut(
                    stage=stage,
                    decision=decision,
                    reviewed_by=actor,
                    reviewed_at=reviewed_at,
                    note=note,
                )
            )

    cashier_decision = (
        "received" if application.cash_received_by_user_id is not None else "not_received"
    )
    add_step(
        "cashier",
        cashier_decision,
        application.cashier_reviewed_by_user_id,
        application.cashier_reviewed_at,
        application.cashier_review_note,
    )
    payment_actor = _actor_out(db, application.payment_reviewed_by, actor_cache)
    if payment_actor and application.payment_reviewed_at:
        if application.payment_method == "cash":
            payment_decision = (
                "approved"
                if application.payment_status == "cash_approved"
                else "not_approved"
            )
        else:
            payment_decision = application.payment_status
        steps.append(
            SavingsCashReviewOut(
                stage=payment_actor.role_code.lower(),
                decision=payment_decision,
                reviewed_by=payment_actor,
                reviewed_at=application.payment_reviewed_at,
                note=application.payment_review_note,
            )
        )
    add_step(
        "district_forward",
        "forwarded",
        application.district_forwarded_by_user_id,
        application.district_forwarded_at,
    )
    add_step(
        "district_accountant",
        application.payment_status,
        application.district_verified_by_user_id,
        application.district_verified_at,
        application.district_verification_note,
    )
    add_step(
        "branch_manager_forward",
        "forwarded",
        application.branch_forwarded_to_manager_by_user_id,
        application.branch_forwarded_to_manager_at,
    )
    add_step(
        "branch_manager",
        application.application_status,
        application.approved_by,
        application.approved_at,
        application.rejection_reason,
    )
    return sorted(steps, key=lambda step: step.reviewed_at)


def _member_history_stage(application: MemberApplication) -> str:
    if application.application_status in {"approved", "rejected"}:
        return application.application_status
    if application.payment_status in {"cash_pending_cashier", "cash_not_received"}:
        return "cashier_pending"
    if application.payment_status == "cash_received":
        return "accountant_pending"
    if application.application_status == "approval_pending":
        return "manager_pending"
    return application.payment_status


def _member_history_out(
    db: Session,
    application: MemberApplication,
    actor_cache: dict[int, SavingsCashActorOut],
    activity_at: datetime,
) -> CashWorkflowHistoryOut:
    submitted_by = _actor_out(db, application.submitted_by, actor_cache)
    branch = db.get(Office, application.branch_office_id)
    if not branch:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Member history references a missing branch",
        )
    return CashWorkflowHistoryOut(
        application_type="member_registration",
        application_code=application.application_code,
        branch_code=branch.code,
        branch_name=branch.name,
        activity_at=activity_at,
        member_code=application.member_code,
        member_name=application.full_name,
        payment_method=application.payment_method,
        amount=application.membership_fee,
        amount_type="membership_fee",
        payment_status=application.payment_status,
        application_status=application.application_status,
        workflow_stage=_member_history_stage(application),
        submitted_by=submitted_by,
        workflow_audit=_member_review_history(db, application, actor_cache),
        created_at=application.created_at,
    )


def history_date_bounds(
    from_date: date | None,
    to_date: date | None,
    all_dates: bool = False,
) -> tuple[datetime | None, datetime | None]:
    if all_dates:
        if from_date is not None or to_date is not None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "all_dates cannot be combined with from_date or to_date",
            )
        return None, None
    if from_date is None and to_date is None:
        from_date = to_date = datetime.now(_BUSINESS_TIMEZONE).date()
    elif from_date is None or to_date is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Provide both from_date and to_date",
        )
    if from_date > to_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "from_date must be on or before to_date",
        )
    try:
        start = datetime.combine(
            from_date,
            time.min,
            tzinfo=_BUSINESS_TIMEZONE,
        ).astimezone(timezone.utc)
        end = datetime.combine(
            to_date + timedelta(days=1),
            time.min,
            tzinfo=_BUSINESS_TIMEZONE,
        ).astimezone(timezone.utc)
    except OverflowError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Date range is outside the supported range",
        ) from exc
    return start.replace(tzinfo=None), end.replace(tzinfo=None)


def _workflow_history_records(
    db: Session,
    member_applications: list[MemberApplication],
    savings_applications: list[SavingsAccountApplication],
    share_applications: list[Share],
    investment_enrollments: list[InvestmentEnrollment],
    activity_at_by_key: dict[tuple[str, int], datetime],
    share_activity_at_by_id: dict[int, datetime],
    investment_activity_at_by_id: dict[int, datetime],
    limit: int = 100,
    offset: int = 0,
) -> list[CashWorkflowHistoryOut]:
    actor_cache: dict[int, SavingsCashActorOut] = {}
    history = [
        _member_history_out(
            db,
            application,
            actor_cache,
            activity_at_by_key[("member_registration", application.id)],
        )
        for application in member_applications
    ]
    savings_ids = [application.id for application in savings_applications]
    reviews = (
        db.query(SavingsCashApplicationReview)
        .filter(SavingsCashApplicationReview.application_id.in_(savings_ids))
        .order_by(SavingsCashApplicationReview.id)
        .all()
        if savings_ids
        else []
    )
    reviews_by_application: dict[int, list[SavingsCashApplicationReview]] = {}
    for review in reviews:
        reviews_by_application.setdefault(review.application_id, []).append(review)

    share_ids = [share.id for share in share_applications]
    share_reviews = (
        db.query(ShareWorkflowReview)
        .filter(ShareWorkflowReview.share_id.in_(share_ids))
        .order_by(ShareWorkflowReview.id)
        .all()
        if share_ids
        else []
    )
    reviews_by_share: dict[int, list[ShareWorkflowReview]] = {}
    for review in share_reviews:
        reviews_by_share.setdefault(review.share_id, []).append(review)

    for application in savings_applications:
        member = db.get(MemberApplication, application.member_application_id)
        branch = db.get(Office, application.branch_office_id)
        account = (
            db.query(SavingsAccount)
            .filter(SavingsAccount.application_id == application.id)
            .first()
        )
        transaction = (
            db.query(SavingsAccountTransaction)
            .filter(SavingsAccountTransaction.application_id == application.id)
            .first()
        )
        if not member:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings history references a missing member application",
            )
        if not branch:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings history references a missing branch",
            )
        if account and not transaction:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings account is missing its opening-deposit ledger entry",
            )
        history.append(
            CashWorkflowHistoryOut(
                application_type="savings",
                application_code=application.application_code,
                branch_code=branch.code,
                branch_name=branch.name,
                activity_at=activity_at_by_key[("savings", application.id)],
                member_code=member.member_code,
                member_name=member.full_name,
                payment_method=application.payment_method or "cash",
                amount=application.deposit_amount,
                amount_type="opening_deposit",
                payment_status=_savings_payment_status(
                    application,
                    reviews_by_application.get(application.id, []),
                    account is not None,
                ),
                application_status=application.application_status,
                workflow_stage=_workflow_stage(
                    application,
                    reviews_by_application.get(application.id, []),
                ),
                submitted_by=_actor_out(db, application.submitted_by, actor_cache),
                workflow_audit=_reviews_out(
                    db,
                    reviews_by_application.get(application.id, []),
                    actor_cache,
                ),
                account_number=account.account_number if account else None,
                account_balance=account.balance if account else None,
                credited_amount=transaction.amount if transaction else None,
                account_credit_status=(
                    "credited" if transaction else "not_credited"
                ),
                created_at=application.created_at,
            )
        )

    for share in share_applications:
        member = db.get(MemberApplication, share.member_application_id)
        branch = db.get(Office, member.branch_office_id) if member else None
        if not member:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Share history references a missing member application",
            )
        if not branch:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Share history references a missing branch",
            )
        share_reviews_for_record = reviews_by_share.get(share.id, [])
        workflow_stage = (
            _online_share_stage(share, share_reviews_for_record)
            if share.payment_method == "ONLINE"
            else _cash_share_stage(share, share_reviews_for_record)
        )
        payment_review = next(
            (
                review
                for review in reversed(share_reviews_for_record)
                if review.stage
                in {
                    "cashier",
                    "accountant",
                    "online_accountant",
                    "district_accountant",
                }
            ),
            None,
        )
        history.append(
            CashWorkflowHistoryOut(
                application_type="shares",
                application_code=share.share_number,
                branch_code=branch.code,
                branch_name=branch.name,
                activity_at=share_activity_at_by_id[share.id],
                member_code=share.member_code or member.member_code,
                member_name=member.full_name,
                payment_method=share.payment_method.lower(),
                amount=share.total_amount,
                amount_type="share_purchase",
                payment_status=payment_review.decision if payment_review else None,
                application_status=share.status.lower(),
                workflow_stage=workflow_stage,
                submitted_by=_actor_out(db, share.submitted_by, actor_cache),
                workflow_audit=[
                    SavingsCashReviewOut(
                        stage=review.stage,
                        decision=review.decision,
                        reviewed_by=_actor_out(
                            db,
                            review.reviewed_by_user_id,
                            actor_cache,
                        ),
                        reviewed_at=review.reviewed_at,
                        note=review.note,
                    )
                    for review in share_reviews_for_record
                ],
                created_at=share.created_at,
            )
        )

    investment_ids = [enrollment.id for enrollment in investment_enrollments]
    investment_reviews = (
        db.query(InvestmentEnrollmentReview)
        .filter(InvestmentEnrollmentReview.enrollment_id.in_(investment_ids))
        .order_by(InvestmentEnrollmentReview.id)
        .all()
        if investment_ids
        else []
    )
    reviews_by_enrollment: dict[int, list[InvestmentEnrollmentReview]] = {}
    for review in investment_reviews:
        reviews_by_enrollment.setdefault(review.enrollment_id, []).append(review)

    for enrollment in investment_enrollments:
        member = db.get(MemberApplication, enrollment.member_application_id)
        scheme = db.get(InvestmentScheme, enrollment.scheme_id)
        branch = db.get(Office, enrollment.branch_office_id)
        if not member or not branch or not scheme:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Investment history references a missing member, scheme, or branch",
            )
        enrollment_reviews = reviews_by_enrollment.get(enrollment.id, [])
        latest_payment_review = next(
            (
                review
                for review in reversed(enrollment_reviews)
                if review.stage
                in {
                    "cashier",
                    "accountant",
                    "online_accountant",
                    "district_accountant",
                }
            ),
            None,
        )
        history.append(
            CashWorkflowHistoryOut(
                application_type="investment",
                application_code=enrollment.application_code,
                branch_code=branch.code,
                branch_name=branch.name,
                activity_at=investment_activity_at_by_id[enrollment.id],
                member_code=member.member_code,
                member_name=member.full_name,
                payment_method=enrollment.payment_method,
                amount=enrollment.installment_amount,
                amount_type="investment_installment",
                payment_status=(
                    latest_payment_review.decision
                    if latest_payment_review
                    else None
                ),
                application_status=enrollment.application_status,
                workflow_stage=_investment_enrollment_stage(
                    enrollment,
                    enrollment_reviews,
                ),
                submitted_by=_actor_out(db, enrollment.submitted_by, actor_cache),
                workflow_audit=[
                    SavingsCashReviewOut(
                        stage=review.stage,
                        decision=review.decision,
                        reviewed_by=_actor_out(
                            db,
                            review.reviewed_by_user_id,
                            actor_cache,
                        ),
                        reviewed_at=review.reviewed_at,
                        note=review.note,
                    )
                    for review in enrollment_reviews
                ],
                account_number=enrollment.account_number,
                scheme_code=scheme.code,
                scheme_name=scheme.name,
                payment_frequency=enrollment.payment_frequency,
                created_at=enrollment.created_at,
            )
        )

    history = [
        item.model_copy(
            update={"activity_at": _activity_at_utc(item.activity_at)}
        )
        for item in history
    ]
    history.sort(key=lambda item: item.activity_at, reverse=True)
    return history[offset : offset + limit]


def _member_action_fields(role_code: str) -> tuple[tuple[str, str], ...]:
    fields = {
        "CASHIER": (
            ("cashier_reviewed_by_user_id", "cashier_reviewed_at"),
        ),
        "BRANCH_ACCOUNTANT": (
            ("payment_reviewed_by", "payment_reviewed_at"),
            ("district_forwarded_by_user_id", "district_forwarded_at"),
            (
                "branch_forwarded_to_manager_by_user_id",
                "branch_forwarded_to_manager_at",
            ),
        ),
        "BRANCH_MANAGER": (("approved_by", "approved_at"),),
        "DISTRICT_ACCOUNTANT": (
            ("district_verified_by_user_id", "district_verified_at"),
        ),
    }
    return fields[role_code]


def _timestamp_in_range(
    value: datetime | None,
    start_at: datetime | None,
    end_at: datetime | None,
) -> bool:
    return value is not None and (
        start_at is None or value >= start_at
    ) and (end_at is None or value < end_at)


def _member_activity_at(
    application: MemberApplication,
    role_code: str,
    user_id: int,
    start_at: datetime | None,
    end_at: datetime | None,
) -> datetime:
    timestamps = [
        getattr(application, timestamp_field)
        for actor_field, timestamp_field in _member_action_fields(role_code)
        if getattr(application, actor_field) == user_id
        and _timestamp_in_range(
            getattr(application, timestamp_field),
            start_at,
            end_at,
        )
    ]
    return max(timestamps)


def list_branch_cash_workflow_history(
    db: Session,
    user: User,
    role_code: str,
    limit: int = 100,
    offset: int = 0,
    from_date: date | None = None,
    to_date: date | None = None,
    all_dates: bool = False,
    application_type: CashWorkflowApplicationType | None = None,
) -> list[CashWorkflowHistoryOut]:
    branch = _branch_for_staff(db, user, role_code)
    start_at, end_at = history_date_bounds(from_date, to_date, all_dates)
    count = limit + offset

    member_applications = []
    if application_type in (None, "member_registration"):
        member_action_conditions = []
        for actor_field, timestamp_field in _member_action_fields(role_code):
            actor_column = getattr(MemberApplication, actor_field)
            timestamp_column = getattr(MemberApplication, timestamp_field)
            conditions = [actor_column == user.id, timestamp_column.isnot(None)]
            if start_at is not None:
                conditions.append(timestamp_column >= start_at)
            if end_at is not None:
                conditions.append(timestamp_column < end_at)
            member_action_conditions.append(and_(*conditions))
        member_query = db.query(MemberApplication).filter(
            MemberApplication.branch_office_id == branch.id,
            or_(*member_action_conditions),
        )
        if role_code == "CASHIER":
            member_query = member_query.filter(MemberApplication.payment_method == "cash")
        member_applications = (
            member_query.order_by(MemberApplication.updated_at.desc())
            .limit(count)
            .all()
        )

    savings_stages = {
        "CASHIER": ("cashier",),
        "BRANCH_ACCOUNTANT": (
            "accountant",
            "online_accountant",
            "district_forward",
            "branch_manager_forward",
        ),
        "BRANCH_MANAGER": ("manager",),
    }.get(role_code)
    if savings_stages is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Role {role_code} cannot access Savings workflow history",
        )
    savings_activity_at = {}
    if application_type in (None, "savings"):
        savings_review_query = (
            db.query(
                SavingsCashApplicationReview.application_id,
                func.max(SavingsCashApplicationReview.reviewed_at).label("activity_at"),
            )
            .join(
                SavingsAccountApplication,
                SavingsAccountApplication.id
                == SavingsCashApplicationReview.application_id,
            )
            .filter(
                SavingsAccountApplication.branch_office_id == branch.id,
                SavingsCashApplicationReview.reviewed_by_user_id == user.id,
                SavingsCashApplicationReview.stage.in_(savings_stages),
            )
        )
        if role_code == "CASHIER":
            savings_review_query = savings_review_query.filter(
                SavingsAccountApplication.payment_method == "cash"
            )
        if start_at is not None:
            savings_review_query = savings_review_query.filter(
                SavingsCashApplicationReview.reviewed_at >= start_at
            )
        if end_at is not None:
            savings_review_query = savings_review_query.filter(
                SavingsCashApplicationReview.reviewed_at < end_at
            )
        savings_activity_at = {
            application_id: activity_at
            for application_id, activity_at in (
                savings_review_query
                .group_by(SavingsCashApplicationReview.application_id)
                .order_by(func.max(SavingsCashApplicationReview.reviewed_at).desc())
                .limit(count)
                .all()
            )
        }
    savings_applications = db.query(SavingsAccountApplication).filter(
        SavingsAccountApplication.id.in_(savings_activity_at)
    ).all() if savings_activity_at else []
    share_stages = {
        "CASHIER": ("cashier",),
        "BRANCH_ACCOUNTANT": (
            "accountant",
            "online_accountant",
            "district_forward",
            "branch_manager_forward",
        ),
        "BRANCH_MANAGER": ("branch_manager",),
    }.get(role_code)
    if share_stages is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Role {role_code} cannot access share workflow history",
        )
    share_activity_query = (
        db.query(
            ShareWorkflowReview.share_id,
            func.max(ShareWorkflowReview.reviewed_at).label("activity_at"),
        )
        .join(Share, Share.id == ShareWorkflowReview.share_id)
        .join(MemberApplication, MemberApplication.id == Share.member_application_id)
        .filter(
            MemberApplication.branch_office_id == branch.id,
            Share.source_type == "purchase",
            ShareWorkflowReview.reviewed_by_user_id == user.id,
            ShareWorkflowReview.stage.in_(share_stages),
        )
    )
    if role_code == "CASHIER":
        share_activity_query = share_activity_query.filter(
            Share.payment_method == "CASH"
        )
    if start_at is not None:
        share_activity_query = share_activity_query.filter(
            ShareWorkflowReview.reviewed_at >= start_at
        )
    if end_at is not None:
        share_activity_query = share_activity_query.filter(
            ShareWorkflowReview.reviewed_at < end_at
        )
    share_activity_at_by_id = (
        {
            share_id: activity_at
            for share_id, activity_at in (
                share_activity_query
                .group_by(ShareWorkflowReview.share_id)
                .order_by(func.max(ShareWorkflowReview.reviewed_at).desc())
                .limit(count)
                .all()
            )
        }
        if application_type in (None, "shares")
        else {}
    )
    share_applications = (
        db.query(Share).filter(Share.id.in_(share_activity_at_by_id)).all()
        if share_activity_at_by_id
        else []
    )
    investment_stages = {
        "CASHIER": ("cashier",),
        "BRANCH_ACCOUNTANT": (
            "accountant",
            "online_accountant",
            "district_forward",
            "branch_manager_forward",
        ),
        "BRANCH_MANAGER": ("manager",),
    }.get(role_code)
    if investment_stages is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Role {role_code} cannot access investment enrollment history",
        )
    investment_activity_at_by_id = {}
    if application_type in (None, "investment"):
        investment_activity_query = (
            db.query(
                InvestmentEnrollmentReview.enrollment_id,
                func.max(InvestmentEnrollmentReview.reviewed_at).label("activity_at"),
            )
            .join(
                InvestmentEnrollment,
                InvestmentEnrollment.id
                == InvestmentEnrollmentReview.enrollment_id,
            )
            .filter(
                InvestmentEnrollment.branch_office_id == branch.id,
                InvestmentEnrollmentReview.reviewed_by_user_id == user.id,
                InvestmentEnrollmentReview.stage.in_(investment_stages),
            )
        )
        if start_at is not None:
            investment_activity_query = investment_activity_query.filter(
                InvestmentEnrollmentReview.reviewed_at >= start_at
            )
        if end_at is not None:
            investment_activity_query = investment_activity_query.filter(
                InvestmentEnrollmentReview.reviewed_at < end_at
            )
        investment_activity_at_by_id = {
            enrollment_id: activity_at
            for enrollment_id, activity_at in (
                investment_activity_query
                .group_by(InvestmentEnrollmentReview.enrollment_id)
                .order_by(func.max(InvestmentEnrollmentReview.reviewed_at).desc())
                .limit(count)
                .all()
            )
        }
    investment_enrollments = (
        db.query(InvestmentEnrollment)
        .filter(InvestmentEnrollment.id.in_(investment_activity_at_by_id))
        .all()
        if investment_activity_at_by_id
        else []
    )
    activity_at_by_key = {
        ("member_registration", application.id): _member_activity_at(
            application,
            role_code,
            user.id,
            start_at,
            end_at,
        )
        for application in member_applications
    }
    activity_at_by_key.update(
        {
            ("savings", application_id): activity_at
            for application_id, activity_at in savings_activity_at.items()
        }
    )
    return _workflow_history_records(
        db,
        member_applications,
        savings_applications,
        share_applications,
        investment_enrollments,
        activity_at_by_key,
        share_activity_at_by_id,
        investment_activity_at_by_id,
        limit,
        offset,
    )


def list_district_cash_workflow_history(
    db: Session,
    district_accountant: User,
    limit: int = 100,
    offset: int = 0,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_code: str | None = None,
    all_dates: bool = False,
    application_type: DistrictWorkflowApplicationType | None = None,
) -> list[CashWorkflowHistoryOut]:
    district = _district_for_staff(db, district_accountant)
    start_at, end_at = history_date_bounds(from_date, to_date, all_dates)
    count = limit + offset

    normalized_branch_code = None
    if branch_code is not None:
        normalized_branch_code = branch_code.strip().upper()
        if not normalized_branch_code:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "branch_code cannot be blank",
            )

    member_applications = []
    if application_type in (None, "member_registration"):
        member_action_conditions = []
        for actor_field, timestamp_field in _member_action_fields("DISTRICT_ACCOUNTANT"):
            actor_column = getattr(MemberApplication, actor_field)
            timestamp_column = getattr(MemberApplication, timestamp_field)
            conditions = [
                actor_column == district_accountant.id,
                timestamp_column.isnot(None),
            ]
            if start_at is not None:
                conditions.append(timestamp_column >= start_at)
            if end_at is not None:
                conditions.append(timestamp_column < end_at)
            member_action_conditions.append(and_(*conditions))
        member_query = (
            db.query(MemberApplication)
            .join(Office, Office.id == MemberApplication.branch_office_id)
            .filter(
                Office.district_id == district.id,
                Office.office_type == "branch",
                or_(*member_action_conditions),
            )
        )
        if normalized_branch_code is not None:
            member_query = member_query.filter(Office.code == normalized_branch_code)
        member_applications = (
            member_query.order_by(MemberApplication.updated_at.desc())
            .limit(count)
            .all()
        )
    savings_review_query = None
    if application_type in (None, "savings"):
        savings_review_query = (
            db.query(
                SavingsCashApplicationReview.application_id,
                func.max(SavingsCashApplicationReview.reviewed_at).label("activity_at"),
            )
            .join(
                SavingsAccountApplication,
                SavingsAccountApplication.id
                == SavingsCashApplicationReview.application_id,
            )
            .join(Office, Office.id == SavingsAccountApplication.branch_office_id)
            .filter(
                Office.district_id == district.id,
                Office.office_type == "branch",
                SavingsCashApplicationReview.reviewed_by_user_id == district_accountant.id,
                SavingsCashApplicationReview.stage == "district_accountant",
            )
        )
    if savings_review_query is not None and start_at is not None:
        savings_review_query = savings_review_query.filter(
            SavingsCashApplicationReview.reviewed_at >= start_at
        )
    if savings_review_query is not None and end_at is not None:
        savings_review_query = savings_review_query.filter(
            SavingsCashApplicationReview.reviewed_at < end_at
        )
    if savings_review_query is not None and normalized_branch_code is not None:
        savings_review_query = savings_review_query.filter(
            Office.code == normalized_branch_code
        )

    savings_activity_rows = (
        savings_review_query
        .group_by(SavingsCashApplicationReview.application_id)
        .order_by(func.max(SavingsCashApplicationReview.reviewed_at).desc())
        .limit(count)
        .all()
        if savings_review_query is not None
        else []
    )
    savings_activity_at = {
        application_id: activity_at
        for application_id, activity_at in savings_activity_rows
    }
    savings_applications = db.query(SavingsAccountApplication).filter(
        SavingsAccountApplication.id.in_(savings_activity_at)
    ).all() if savings_activity_at else []
    share_activity_query = (
        db.query(
            ShareWorkflowReview.share_id,
            func.max(ShareWorkflowReview.reviewed_at).label("activity_at"),
        )
        .join(Share, Share.id == ShareWorkflowReview.share_id)
        .join(MemberApplication, MemberApplication.id == Share.member_application_id)
        .join(Office, Office.id == MemberApplication.branch_office_id)
        .filter(
            Office.district_id == district.id,
            Office.office_type == "branch",
            Share.source_type == "purchase",
            ShareWorkflowReview.reviewed_by_user_id == district_accountant.id,
            ShareWorkflowReview.stage == "district_accountant",
        )
    )
    if start_at is not None:
        share_activity_query = share_activity_query.filter(
            ShareWorkflowReview.reviewed_at >= start_at
        )
    if end_at is not None:
        share_activity_query = share_activity_query.filter(
            ShareWorkflowReview.reviewed_at < end_at
        )
    if normalized_branch_code is not None:
        share_activity_query = share_activity_query.filter(
            Office.code == normalized_branch_code
        )
    share_activity_at_by_id = (
        {
            share_id: activity_at
            for share_id, activity_at in (
                share_activity_query
                .group_by(ShareWorkflowReview.share_id)
                .order_by(func.max(ShareWorkflowReview.reviewed_at).desc())
                .limit(count)
                .all()
            )
        }
        if application_type in (None, "shares")
        else {}
    )
    share_applications = (
        db.query(Share).filter(Share.id.in_(share_activity_at_by_id)).all()
        if share_activity_at_by_id
        else []
    )
    investment_activity_query = (
        db.query(
            InvestmentEnrollmentReview.enrollment_id,
            func.max(InvestmentEnrollmentReview.reviewed_at).label("activity_at"),
        )
        .join(
            InvestmentEnrollment,
            InvestmentEnrollment.id == InvestmentEnrollmentReview.enrollment_id,
        )
        .join(Office, Office.id == InvestmentEnrollment.branch_office_id)
        .filter(
            Office.district_id == district.id,
            Office.office_type == "branch",
            InvestmentEnrollmentReview.reviewed_by_user_id == district_accountant.id,
            InvestmentEnrollmentReview.stage == "district_accountant",
        )
        if application_type in (None, "investment")
        else None
    )
    if investment_activity_query is not None and start_at is not None:
        investment_activity_query = investment_activity_query.filter(
            InvestmentEnrollmentReview.reviewed_at >= start_at
        )
    if investment_activity_query is not None and end_at is not None:
        investment_activity_query = investment_activity_query.filter(
            InvestmentEnrollmentReview.reviewed_at < end_at
        )
    if investment_activity_query is not None and normalized_branch_code is not None:
        investment_activity_query = investment_activity_query.filter(
            Office.code == normalized_branch_code
        )
    investment_activity_at_by_id = (
        {
            enrollment_id: activity_at
            for enrollment_id, activity_at in (
                investment_activity_query
                .group_by(InvestmentEnrollmentReview.enrollment_id)
                .order_by(func.max(InvestmentEnrollmentReview.reviewed_at).desc())
                .limit(count)
                .all()
            )
        }
        if investment_activity_query is not None
        else {}
    )
    investment_enrollments = (
        db.query(InvestmentEnrollment)
        .filter(InvestmentEnrollment.id.in_(investment_activity_at_by_id))
        .all()
        if investment_activity_at_by_id
        else []
    )
    activity_at_by_key = {
        ("member_registration", application.id): _member_activity_at(
            application,
            "DISTRICT_ACCOUNTANT",
            district_accountant.id,
            start_at,
            end_at,
        )
        for application in member_applications
    }
    activity_at_by_key.update(
        {
            ("savings", application_id): activity_at
            for application_id, activity_at in savings_activity_at.items()
        }
    )
    return _workflow_history_records(
        db,
        member_applications,
        savings_applications,
        share_applications,
        investment_enrollments,
        activity_at_by_key,
        share_activity_at_by_id,
        investment_activity_at_by_id,
        limit,
        offset,
    )
