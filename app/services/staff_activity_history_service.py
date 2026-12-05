from datetime import date, datetime, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func, literal, union_all
from sqlalchemy.orm import Session

from app.models.account_application import SavingsAccountApplication
from app.models.member_application import MemberApplication
from app.models.share import Share
from app.models.user import User
from app.schemas.staff_activity_history import (
    ApplicationType,
    PaymentMethod,
    StaffActivityHistoryFiltersOut,
    StaffActivityHistoryOut,
    StaffActivityPaymentSummaryOut,
    StaffActivityRecordOut,
    StaffActivitySummaryOut,
    StaffActivityTypeSummaryOut,
)
from app.services.staff_workflow_history_service import history_date_bounds


def _activity_union(
    db: Session,
    staff: User,
    application_type: ApplicationType | None,
    start_at: datetime | None,
    end_at: datetime | None,
):
    statements = []

    def apply_date_filter(query, column, *, timezone_aware: bool = False):
        start = start_at
        end = end_at
        if timezone_aware:
            start = start.replace(tzinfo=timezone.utc) if start else None
            end = end.replace(tzinfo=timezone.utc) if end else None
        if start is not None:
            query = query.filter(column >= start)
        if end is not None:
            query = query.filter(column < end)
        return query

    if application_type in (None, "member_registration"):
        registration_share_amount = (
            db.query(func.coalesce(func.sum(Share.total_amount), 0))
            .filter(
                Share.member_application_id == MemberApplication.id,
                Share.source_type == "registration",
            )
            .correlate(MemberApplication)
            .scalar_subquery()
        )
        query = db.query(
            MemberApplication.id.label("record_id"),
            MemberApplication.application_code.label("application_code"),
            MemberApplication.full_name.label("member_name"),
            literal("member_registration").label("application_type"),
            func.lower(MemberApplication.application_status).label("status"),
            func.lower(MemberApplication.payment_method).label("payment_method"),
            (
                MemberApplication.membership_fee + registration_share_amount
            ).label("amount"),
            MemberApplication.created_at.label("created_at"),
        ).filter(MemberApplication.submitted_by == staff.id)
        statements.append(
            apply_date_filter(query, MemberApplication.created_at)
        )

    if application_type in (None, "savings"):
        query = (
            db.query(
                SavingsAccountApplication.id.label("record_id"),
                SavingsAccountApplication.application_code.label("application_code"),
                MemberApplication.full_name.label("member_name"),
                literal("savings").label("application_type"),
                func.lower(SavingsAccountApplication.application_status).label("status"),
                func.lower(SavingsAccountApplication.payment_method).label(
                    "payment_method"
                ),
                SavingsAccountApplication.deposit_amount.label("amount"),
                SavingsAccountApplication.created_at.label("created_at"),
            )
            .join(
                MemberApplication,
                MemberApplication.id == SavingsAccountApplication.member_application_id,
            )
            .filter(SavingsAccountApplication.submitted_by == staff.id)
        )
        statements.append(
            apply_date_filter(query, SavingsAccountApplication.created_at)
        )

    if application_type in (None, "shares"):
        query = (
            db.query(
                Share.id.label("record_id"),
                Share.share_number.label("application_code"),
                MemberApplication.full_name.label("member_name"),
                literal("shares").label("application_type"),
                func.lower(Share.status).label("status"),
                func.lower(Share.payment_method).label("payment_method"),
                Share.total_amount.label("amount"),
                Share.created_at.label("created_at"),
            )
            .join(MemberApplication, MemberApplication.id == Share.member_application_id)
            .filter(
                Share.submitted_by == staff.id,
                Share.source_type == "purchase",
            )
        )
        statements.append(
            apply_date_filter(query, Share.created_at, timezone_aware=True)
        )

    if len(statements) == 1:
        return statements[0].subquery()
    return union_all(*statements).subquery()


def _payment_method(value: str | None) -> PaymentMethod:
    if value == "cash":
        return "cash"
    if value == "online":
        return "online"
    return "not_set"


def _summary(
    db: Session,
    activity,
    selected_application_type: ApplicationType | None,
):
    grouped = (
        db.query(
            activity.c.application_type,
            activity.c.payment_method,
            func.count().label("application_count"),
            func.coalesce(func.sum(activity.c.amount), 0).label("application_amount"),
        )
        .group_by(activity.c.application_type, activity.c.payment_method)
        .all()
    )
    by_type: dict[str, dict[str, tuple[int, Decimal]]] = {}
    total_count = 0
    total_amount = Decimal("0")
    cash_application_count = 0
    cash_application_amount = Decimal("0")
    online_application_count = 0
    online_application_amount = Decimal("0")
    for row in grouped:
        application_type = row.application_type
        method = _payment_method(row.payment_method)
        count = int(row.application_count)
        amount = Decimal(row.application_amount or 0)
        by_type.setdefault(application_type, {})[method] = (count, amount)
        total_count += count
        total_amount += amount
        if method == "cash":
            cash_application_count += count
            cash_application_amount += amount
        elif method == "online":
            online_application_count += count
            online_application_amount += amount

    summaries = []
    application_types = (
        (selected_application_type,)
        if selected_application_type is not None
        else ("member_registration", "savings", "shares")
    )
    for application_type in application_types:
        methods = by_type.get(application_type)
        methods = methods or {}
        payment_summaries = [
            StaffActivityPaymentSummaryOut(
                payment_method=method,
                application_count=methods.get(
                    method,
                    (0, Decimal("0")),
                )[0],
                application_amount=methods.get(
                    method,
                    (0, Decimal("0")),
                )[1],
            )
            for method in ("cash", "online", "not_set")
        ]
        summaries.append(
            StaffActivityTypeSummaryOut(
                application_type=application_type,
                application_count=sum(item.application_count for item in payment_summaries),
                application_amount=sum(
                    (item.application_amount for item in payment_summaries),
                    Decimal("0"),
                ),
                payment_methods=payment_summaries,
            )
        )
    return StaffActivitySummaryOut(
        application_count=total_count,
        application_amount=total_amount,
        cash_application_count=cash_application_count,
        cash_application_amount=cash_application_amount,
        online_application_count=online_application_count,
        online_application_amount=online_application_amount,
        by_application_type=summaries,
    )


def get_staff_activity_history(
    db: Session,
    staff: User,
    *,
    application_type: ApplicationType | None = None,
    from_date: date | None = None,
    to_date: date | None = None,
    all_dates: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> StaffActivityHistoryOut:
    if limit < 1 or limit > 100 or offset < 0:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "limit must be between 1 and 100 and offset cannot be negative",
        )
    start_at, end_at = history_date_bounds(from_date, to_date, all_dates)
    activity = _activity_union(
        db,
        staff,
        application_type,
        start_at,
        end_at,
    )
    summary = _summary(db, activity, application_type)
    total_records = int(db.query(func.count()).select_from(activity).scalar() or 0)
    rows = (
        db.query(activity)
        .order_by(
            activity.c.created_at.desc(),
            activity.c.application_type,
            activity.c.record_id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    records = [
        StaffActivityRecordOut(
            application_code=row.application_code,
            member_name=row.member_name,
            application_type=row.application_type,
            status=row.status,
            amount=Decimal(row.amount or 0),
            payment_method=_payment_method(row.payment_method),
            created_at=row.created_at,
        )
        for row in rows
    ]
    filters = StaffActivityHistoryFiltersOut(
        application_type=application_type,
        from_date=from_date,
        to_date=to_date,
        all_dates=all_dates,
    )
    if not all_dates and from_date is None and to_date is None:
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        filters = StaffActivityHistoryFiltersOut(
            application_type=application_type,
            from_date=today,
            to_date=today,
            all_dates=False,
        )
    return StaffActivityHistoryOut(
        filters=filters,
        summary=summary,
        total_records=total_records,
        limit=limit,
        offset=offset,
        records=records,
    )
