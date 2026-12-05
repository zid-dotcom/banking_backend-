from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.staff_activity_history import StaffActivityHistoryOut
from app.services import staff_activity_history_service

router = APIRouter()


@router.get(
    "/staff/activity-history",
    response_model=StaffActivityHistoryOut,
    tags=["Staff Activity History APIs"],
    summary="View this staff member's application counts, amounts, and records",
    description=(
        "Returns this staff member's own member registrations, Savings applications, "
        "and share purchases. Date filters use Asia/Kolkata, default to today, and "
        "support an inclusive from_date/to_date range or all_dates=true. Cash and "
        "online totals count submitted application amounts regardless of workflow "
        "status; each record includes its current status."
    ),
)
def get_staff_activity_history(
    application_type: Annotated[
        Literal["member_registration", "savings", "shares"] | None,
        Query(description="Optional application type filter; omit to include all"),
    ] = None,
    from_date: Annotated[
        date | None,
        Query(description="Inclusive start date, YYYY-MM-DD"),
    ] = None,
    to_date: Annotated[
        date | None,
        Query(description="Inclusive end date, YYYY-MM-DD"),
    ] = None,
    all_dates: bool = Query(
        default=False,
        description="Include all dates; cannot be combined with from_date or to_date.",
    ),
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return staff_activity_history_service.get_staff_activity_history(
        db,
        staff,
        application_type=application_type,
        from_date=from_date,
        to_date=to_date,
        all_dates=all_dates,
        limit=limit,
        offset=offset,
    )
