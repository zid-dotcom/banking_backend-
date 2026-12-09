from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.models.user import User
from app.schemas.share import ShareWorkflowOut
from app.schemas.savings_cash_workflow import SavingsCashApplicationOut
from app.schemas.staff_applications import (
    ApprovedSharesListOut,
    StaffMemberApplicationOut,
)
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


@router.get(
    "/staff/shares/my-applications/pending",
    response_model=list[ShareWorkflowOut],
    tags=["Staff - My Applications APIs"],
    summary="List your pending share purchases",
)
def list_my_pending_share_applications(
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
    return staff_applications_service.list_my_pending_share_applications(
        db,
        staff,
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


@router.get(
    "/staff/shares/my-applications/approved",
    response_model=list[ShareWorkflowOut],
    tags=["Staff - My Applications APIs"],
    summary="List your approved share purchases",
)
def list_my_approved_share_applications(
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
    return staff_applications_service.list_my_approved_share_applications(
        db,
        staff,
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


@router.get(
    "/district-accountant/member-registration/applications/approved",
    response_model=list[StaffMemberApplicationOut],
    tags=["District Accountant Approved Application APIs"],
    summary="List approved member registrations in the district",
)
def list_district_approved_member_applications(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    branch_code: Annotated[
        str | None,
        Query(max_length=30, description="Optional branch code within your district"),
    ] = None,
    db: Session = Depends(get_db),
    district_accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return staff_applications_service.list_district_approved_member_applications(
        db,
        district_accountant,
        limit,
        offset,
        branch_code,
    )


@router.get(
    "/district-accountant/savings-account-applications/approved",
    response_model=list[SavingsCashApplicationOut],
    tags=["District Accountant Approved Application APIs"],
    summary="List approved Savings applications in the district",
    description=(
        "Includes account number, current balance, opening-deposit amount, "
        "credit status, and workflow audit."
    ),
)
async def list_district_approved_savings_applications(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    branch_code: Annotated[
        str | None,
        Query(max_length=30, description="Optional branch code within your district"),
    ] = None,
    db: Session = Depends(get_db),
    district_accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await staff_applications_service.list_district_approved_savings_applications(
        db,
        district_accountant,
        limit,
        offset,
        branch_code,
    )


@router.get(
    "/district-accountant/shares/approved",
    response_model=ApprovedSharesListOut,
    tags=["District Accountant Approved Application APIs"],
    summary="List approved shares in the district",
    description=(
        "Includes approved share purchases and registration shares, with totals "
        "for approved records, share units, and share value. Optionally filter by branch."
    ),
)
def list_district_approved_shares(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    branch_code: Annotated[
        str | None,
        Query(max_length=30, description="Optional branch code within your district"),
    ] = None,
    db: Session = Depends(get_db),
    district_accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return staff_applications_service.list_district_approved_shares(
        db,
        district_accountant,
        limit,
        offset,
        branch_code,
    )


@router.get(
    "/branch-manager/shares/approved",
    response_model=ApprovedSharesListOut,
    tags=["Branch Approved Shares APIs"],
    summary="List approved shares in your branch",
)
def list_branch_manager_approved_shares(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    branch_manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return staff_applications_service.list_branch_approved_shares(
        db,
        branch_manager,
        "BRANCH_MANAGER",
        limit,
        offset,
    )


@router.get(
    "/branch-accountant/shares/approved",
    response_model=ApprovedSharesListOut,
    tags=["Branch Approved Shares APIs"],
    summary="List approved shares in your branch",
)
def list_branch_accountant_approved_shares(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    branch_accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return staff_applications_service.list_branch_approved_shares(
        db,
        branch_accountant,
        "BRANCH_ACCOUNTANT",
        limit,
        offset,
    )
