from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.branch_manager_member_directory import (
    ApprovedMemberListOut,
    ApprovedMemberProfileOut,
    ApprovedMemberSavingsOut,
)
from app.schemas.investment_enrollment import InvestmentEnrollmentOut
from app.schemas.member_auth import MemberSharesOut
from app.schemas.member_auth import MemberFixedDepositAccountDetailsOut
from app.schemas.super_admin_directory import (
    PaginatedResponse,
    SuperAdminApprovedMemberDetailOut,
    SuperAdminApprovedMemberReferralOut,
    SuperAdminApprovedMemberReferralUpdate,
    SuperAdminApprovedSavingsOut,
    SuperAdminApprovedShareOut,
)
from app.services import super_admin_directory_service

router = APIRouter()


@router.get(
    "/super-admin/member-registration/applications/approved",
    response_model=ApprovedMemberListOut,
    tags=["Super Admin Member Directory APIs"],
    summary="Search and list approved members with an optional branch filter",
    description=(
        "Search and branch filters are applied before pagination. Each item includes "
        "member_id for the separate profile, Savings, shares, investment, and "
        "Fixed Deposit APIs."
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


@router.get(
    "/super-admin/members/approved/{member_id}/profile",
    response_model=ApprovedMemberProfileOut,
    response_model_exclude_none=True,
    tags=["Super Admin Member Directory APIs"],
    summary="Get profile and KYC details for one approved member",
)
async def get_super_admin_approved_member_profile(
    member_id: Annotated[int, Path(gt=0)],
    branch_code: Annotated[str | None, Query(max_length=30)] = None,
    db: Session = Depends(get_db),
    super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return await super_admin_directory_service.get_approved_member_profile(
        db,
        member_id,
        branch_code,
    )


@router.get(
    "/super-admin/members/approved/{member_id}/savings-accounts",
    response_model=ApprovedMemberSavingsOut,
    response_model_exclude_none=True,
    tags=["Super Admin Member Directory APIs"],
    summary="Get Savings accounts and balances for one approved member",
)
async def get_super_admin_approved_member_savings(
    member_id: Annotated[int, Path(gt=0)],
    branch_code: Annotated[str | None, Query(max_length=30)] = None,
    db: Session = Depends(get_db),
    super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return await super_admin_directory_service.get_approved_member_savings(
        db,
        member_id,
        branch_code,
    )


@router.get(
    "/super-admin/members/approved/{member_id}/shares",
    response_model=MemberSharesOut,
    response_model_exclude_none=True,
    tags=["Super Admin Member Directory APIs"],
    summary="Get approved shares and purchase details for one member",
)
async def get_super_admin_approved_member_shares(
    member_id: Annotated[int, Path(gt=0)],
    branch_code: Annotated[str | None, Query(max_length=30)] = None,
    db: Session = Depends(get_db),
    super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return await super_admin_directory_service.get_approved_member_shares(
        db,
        member_id,
        branch_code,
    )


@router.get(
    "/super-admin/members/approved/{member_id}/investments",
    response_model=list[InvestmentEnrollmentOut],
    response_model_exclude_none=True,
    tags=["Super Admin Member Directory APIs"],
    summary="Get investment enrollments and payments for one approved member",
)
async def get_super_admin_approved_member_investments(
    member_id: Annotated[int, Path(gt=0)],
    branch_code: Annotated[str | None, Query(max_length=30)] = None,
    db: Session = Depends(get_db),
    super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return await super_admin_directory_service.get_approved_member_investments(
        db,
        member_id,
        branch_code,
    )


@router.get(
    "/super-admin/members/approved/{member_id}/fixed-deposit-accounts",
    response_model=list[MemberFixedDepositAccountDetailsOut],
    response_model_exclude_none=True,
    tags=["Super Admin Member Directory APIs"],
    summary="Get approved Fixed Deposit accounts and payment details for one member",
)
async def get_super_admin_approved_member_fixed_deposits(
    member_id: Annotated[int, Path(gt=0)],
    branch_code: Annotated[str | None, Query(max_length=30)] = None,
    db: Session = Depends(get_db),
    super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return await super_admin_directory_service.get_approved_member_fixed_deposit_accounts(
        db,
        member_id,
        branch_code,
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
