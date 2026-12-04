from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.savings_cash_workflow import SavingsCashApplicationOut
from app.schemas.staff_applications import StaffMemberApplicationOut
from app.services import staff_applications_service

router = APIRouter()


@router.get(
    "/staff/member-registration/my-applications/pending",
    response_model=list[StaffMemberApplicationOut],
    tags=["Staff - My Applications APIs"],
)
def list_my_pending_member_applications(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: date | None = Query(
        default=None,
        description="Inclusive start date. Defaults to today when no date filters are supplied.",
    ),
    to_date: date | None = Query(
        default=None,
        description="Inclusive end date. Defaults to today when no date filters are supplied.",
    ),
    all_dates: bool = Query(
        default=False,
        description="Set true to include all historical records; cannot be combined with from_date or to_date.",
    ),
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return staff_applications_service.list_my_pending_member_applications(
        db,
        staff,
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


@router.get(
    "/staff/member-registration/my-applications/approved",
    response_model=list[StaffMemberApplicationOut],
    tags=["Staff - My Applications APIs"],
)
def list_my_approved_member_applications(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: date | None = Query(
        default=None,
        description="Inclusive start date. Defaults to today when no date filters are supplied.",
    ),
    to_date: date | None = Query(
        default=None,
        description="Inclusive end date. Defaults to today when no date filters are supplied.",
    ),
    all_dates: bool = Query(
        default=False,
        description="Set true to include all historical records; cannot be combined with from_date or to_date.",
    ),
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return staff_applications_service.list_my_approved_member_applications(
        db,
        staff,
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


@router.get(
    "/staff/savings-account-applications/my-applications/pending",
    response_model=list[SavingsCashApplicationOut],
    tags=["Staff - My Applications APIs"],
)
async def list_my_pending_savings_applications(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: date | None = Query(
        default=None,
        description="Inclusive start date. Defaults to today when no date filters are supplied.",
    ),
    to_date: date | None = Query(
        default=None,
        description="Inclusive end date. Defaults to today when no date filters are supplied.",
    ),
    all_dates: bool = Query(
        default=False,
        description="Set true to include all historical records; cannot be combined with from_date or to_date.",
    ),
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return await staff_applications_service.list_my_pending_savings_applications(
        db,
        staff,
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


@router.get(
    "/staff/savings-account-applications/my-applications/approved",
    response_model=list[SavingsCashApplicationOut],
    tags=["Staff - My Applications APIs"],
)
async def list_my_approved_savings_applications(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: date | None = Query(
        default=None,
        description="Inclusive start date. Defaults to today when no date filters are supplied.",
    ),
    to_date: date | None = Query(
        default=None,
        description="Inclusive end date. Defaults to today when no date filters are supplied.",
    ),
    all_dates: bool = Query(
        default=False,
        description="Set true to include all historical records; cannot be combined with from_date or to_date.",
    ),
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return await staff_applications_service.list_my_approved_savings_applications(
        db,
        staff,
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )
