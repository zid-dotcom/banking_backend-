from calendar import monthrange
from datetime import date, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.branch_cash_day import BranchCashDay
from app.models.office import Office


_SUNDAY_HOLIDAY_REASON = "Sunday weekly holiday (automatic)"


def ensure_upcoming_sunday_holidays(db: Session, today: date) -> int:
    last_day = date(today.year, today.month, monthrange(today.year, today.month)[1])
    next_sunday = today + timedelta(days=(6 - today.weekday()) % 7)
    sundays = []
    while next_sunday <= last_day:
        sundays.append(next_sunday)
        next_sunday += timedelta(days=7)
    if not sundays:
        return 0

    branches = (
        db.query(Office)
        .filter(
            Office.office_type == "branch",
            Office.status == "active",
        )
        .all()
    )
    created_count = 0
    for branch in branches:
        if not is_office_active(db, branch.id):
            continue

        existing_dates = {
            row[0]
            for row in db.query(BranchCashDay.business_date)
            .filter(
                BranchCashDay.branch_office_id == branch.id,
                BranchCashDay.business_date.in_(sundays),
            )
            .all()
        }
        for sunday in sundays:
            if sunday in existing_dates:
                continue

            db.add(
                BranchCashDay(
                    branch_office_id=branch.id,
                    business_date=sunday,
                    status="holiday",
                    holiday_reason=_SUNDAY_HOLIDAY_REASON,
                    holiday_marked_at=datetime.utcnow(),
                )
            )
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                exists = (
                    db.query(BranchCashDay.id)
                    .filter(
                        BranchCashDay.branch_office_id == branch.id,
                        BranchCashDay.business_date == sunday,
                    )
                    .first()
                )
                if exists is None:
                    raise
            else:
                created_count += 1

    return created_count
