from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.super_admin_directory import (
    PaginatedResponse,
    SuperAdminApprovedMemberDetailOut,
    SuperAdminApprovedMemberReferralOut,
    SuperAdminApprovedMemberReferralUpdate,
    SuperAdminApprovedMemberSummaryOut,
    SuperAdminApprovedSavingsOut,
    SuperAdminApprovedShareOut,
)
from app.services import super_admin_directory_service

router = APIRouter()


@router.get(
    "/super-admin/member-registration/applications/approved",
    response_model=PaginatedResponse[SuperAdminApprovedMemberSummaryOut],
    tags=["Super Admin Member Directory APIs"],
    summary="Search and list approved members",
    description=(
        "Search is applied before pagination. Use the member detail endpoint to "
        "load Aadhaar and KYC documents for one selected member."
    ),
)
def list_super_admin_approved_members(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    branch_code: Annotated[str | None, Query(max_length=30)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    db: Session = Depends(get_db),
    super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return super_admin_directory_service.list_approved_member_summaries(
        db,
        branch_code,
        search,
        limit,
        offset,
    )


@router.get(
    "/super-admin/member-registration/applications/approved/{member_code}",
    response_model=SuperAdminApprovedMemberDetailOut,
    response_model_exclude_none=True,
    tags=["Super Admin Member Directory APIs"],
    summary="Get one approved member's complete registration details",
)
async def get_super_admin_approved_member(
    member_code: Annotated[str, Path(min_length=1, max_length=40)],
    db: Session = Depends(get_db),
    super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return await super_admin_directory_service.get_approved_member_detail(
        db,
        super_admin,
        member_code,
    )


@router.patch(
    "/super-admin/member-registration/applications/approved/{member_code}/referral-code",
    response_model=SuperAdminApprovedMemberReferralOut,
    tags=["Super Admin Member Directory APIs"],
    summary="Change an approved member's referral attribution",
    description=(
        "Set the member's current referring staff code, or send null to clear it. "
        "The original staff member who submitted the registration remains unchanged."
    ),
)
def update_super_admin_approved_member_referral(
    member_code: Annotated[str, Path(min_length=1, max_length=40)],
    data: SuperAdminApprovedMemberReferralUpdate,
    db: Session = Depends(get_db),
    super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return super_admin_directory_service.update_approved_member_referral(
        db,
        member_code,
        data.referral_code,
    )


@router.get(
    "/super-admin/savings-account-applications/approved",
    response_model=PaginatedResponse[SuperAdminApprovedSavingsOut],
    response_model_exclude_none=True,
    tags=["Super Admin Member Directory APIs"],
    summary="List approved Savings applications with account details",
    description="Search and branch filters are applied before pagination.",
)
def list_super_admin_approved_savings_accounts(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    branch_code: Annotated[str | None, Query(max_length=30)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    db: Session = Depends(get_db),
    super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return super_admin_directory_service.list_approved_savings_accounts(
        db,
        branch_code,
        search,
        limit,
        offset,
    )


@router.get(
    "/super-admin/shares/approved",
    response_model=PaginatedResponse[SuperAdminApprovedShareOut],
    tags=["Super Admin Member Directory APIs"],
    summary="List approved shares",
    description="Search and branch filters are applied before pagination.",
)
def list_super_admin_approved_shares(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    branch_code: Annotated[str | None, Query(max_length=30)] = None,
    search: Annotated[str | None, Query(max_length=100)] = None,
    db: Session = Depends(get_db),
    super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return super_admin_directory_service.list_approved_shares(
        db,
        branch_code,
        search,
        limit,
        offset,
    )
