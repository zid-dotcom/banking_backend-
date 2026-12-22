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
from app.services import district_accountant_member_directory_service

router = APIRouter()


@router.get(
    "/district-accountant/members/approved",
    response_model=ApprovedMemberListOut,
    tags=["District Accountant Approved Member Directory APIs"],
    summary="List approved members for a selected branch in your district",
)
def list_district_accountant_approved_members(
    branch_code: Annotated[str, Query(min_length=1, max_length=30)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(max_length=100)] = None,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return district_accountant_member_directory_service.list_approved_members(
        db,
        accountant,
        branch_code,
        limit,
        offset,
        search,
    )


@router.get(
    "/district-accountant/members/approved/{member_id}/profile",
    response_model=ApprovedMemberProfileOut,
    response_model_exclude_none=True,
    tags=["District Accountant Approved Member Directory APIs"],
    summary="Get personal and KYC details for an approved district member",
)
async def get_district_accountant_approved_member_profile(
    member_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await district_accountant_member_directory_service.get_approved_member_profile(
        db,
        accountant,
        member_id,
    )


@router.get(
    "/district-accountant/members/approved/{member_id}/savings-accounts",
    response_model=ApprovedMemberSavingsOut,
    response_model_exclude_none=True,
    tags=["District Accountant Approved Member Directory APIs"],
    summary="Get Savings accounts and balances for an approved district member",
)
async def get_district_accountant_approved_member_savings(
    member_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await district_accountant_member_directory_service.get_approved_member_savings(
        db,
        accountant,
        member_id,
    )


@router.get(
    "/district-accountant/members/approved/{member_id}/shares",
    response_model=MemberSharesOut,
    response_model_exclude_none=True,
    tags=["District Accountant Approved Member Directory APIs"],
    summary="Get share holdings and approved-share totals for a district member",
)
async def get_district_accountant_approved_member_shares(
    member_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await district_accountant_member_directory_service.get_approved_member_shares(
        db,
        accountant,
        member_id,
    )


@router.get(
    "/district-accountant/members/approved/{member_id}/investments",
    response_model=list[InvestmentEnrollmentOut],
    response_model_exclude_none=True,
    tags=["District Accountant Approved Member Directory APIs"],
    summary="Get investment enrollments and payments for a district member",
)
async def get_district_accountant_approved_member_investments(
    member_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await district_accountant_member_directory_service.get_approved_member_investments(
        db,
        accountant,
        member_id,
    )


@router.get(
    "/district-accountant/members/approved/{member_id}/fixed-deposit-accounts",
    response_model=list[MemberFixedDepositAccountDetailsOut],
    response_model_exclude_none=True,
    tags=["District Accountant Approved Member Directory APIs"],
    summary="Get approved Fixed Deposit accounts and payment details",
)
async def get_district_accountant_approved_member_fixed_deposits(
    member_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await district_accountant_member_directory_service.get_approved_member_fixed_deposit_accounts(
        db,
        accountant,
        member_id,
    )
