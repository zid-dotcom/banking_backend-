from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.branch_manager_member_directory import ApprovedMemberListOut
from app.schemas.branch_manager_member_directory import (
    ApprovedMemberProfileOut,
    ApprovedMemberSavingsOut,
)
from app.schemas.investment_enrollment import InvestmentEnrollmentOut
from app.schemas.member_auth import MemberSharesOut
from app.schemas.member_auth import MemberFixedDepositAccountDetailsOut
from app.services import branch_manager_member_directory_service

router = APIRouter()


@router.get(
    "/branch-manager/members/approved",
    response_model=ApprovedMemberListOut,
    tags=["Branch Manager Approved Member Directory APIs"],
    summary="List approved members in the manager's branch",
)
def list_branch_manager_approved_members(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(max_length=100)] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return branch_manager_member_directory_service.list_approved_members(
        db,
        manager,
        limit,
        offset,
        search,
    )


@router.get(
    "/branch-manager/members/approved/{member_id}/profile",
    response_model=ApprovedMemberProfileOut,
    response_model_exclude_none=True,
    tags=["Branch Manager Approved Member Directory APIs"],
    summary="Get personal and KYC details for an approved member",
)
async def get_branch_manager_approved_member_profile(
    member_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await branch_manager_member_directory_service.get_approved_member_profile(
        db,
        manager,
        member_id,
    )


@router.get(
    "/branch-manager/members/approved/{member_id}/savings-accounts",
    response_model=ApprovedMemberSavingsOut,
    response_model_exclude_none=True,
    tags=["Branch Manager Approved Member Directory APIs"],
    summary="Get Savings accounts and balances for an approved member",
)
async def get_branch_manager_approved_member_savings(
    member_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await branch_manager_member_directory_service.get_approved_member_savings(
        db,
        manager,
        member_id,
    )


@router.get(
    "/branch-manager/members/approved/{member_id}/shares",
    response_model=MemberSharesOut,
    response_model_exclude_none=True,
    tags=["Branch Manager Approved Member Directory APIs"],
    summary="Get share holdings and purchase details for an approved member",
)
async def get_branch_manager_approved_member_shares(
    member_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await branch_manager_member_directory_service.get_approved_member_shares(
        db,
        manager,
        member_id,
    )


@router.get(
    "/branch-manager/members/approved/{member_id}/investments",
    response_model=list[InvestmentEnrollmentOut],
    response_model_exclude_none=True,
    tags=["Branch Manager Approved Member Directory APIs"],
    summary="Get investment enrollments and payments for an approved member",
)
async def get_branch_manager_approved_member_investments(
    member_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await branch_manager_member_directory_service.get_approved_member_investments(
        db,
        manager,
        member_id,
    )


@router.get(
    "/branch-manager/members/approved/{member_id}/fixed-deposit-accounts",
    response_model=list[MemberFixedDepositAccountDetailsOut],
    response_model_exclude_none=True,
    tags=["Branch Manager Approved Member Directory APIs"],
    summary="Get approved Fixed Deposit accounts and payment details",
)
async def get_branch_manager_approved_member_fixed_deposits(
    member_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await branch_manager_member_directory_service.get_approved_member_fixed_deposit_accounts(
        db,
        manager,
        member_id,
    )
