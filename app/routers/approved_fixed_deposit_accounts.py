from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.approved_fixed_deposit_accounts import (
    ApprovedFixedDepositAccountListOut,
)
from app.services import approved_fixed_deposit_accounts_service

router = APIRouter()


@router.get(
    "/branch-accountant/fd-accounts/approved",
    response_model=ApprovedFixedDepositAccountListOut,
    response_model_exclude_none=True,
    tags=["Branch Accountant Approved Fixed Deposit APIs"],
    summary="List approved Fixed Deposit accounts and workflow details",
)
async def branch_accountant_list_approved_fd_accounts(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await approved_fixed_deposit_accounts_service.list_branch_accountant_approved_accounts(
        db,
        accountant,
        limit,
        offset,
    )


@router.get(
    "/branch-manager/fd-accounts/approved",
    response_model=ApprovedFixedDepositAccountListOut,
    response_model_exclude_none=True,
    tags=["Branch Manager Approved Fixed Deposit APIs"],
    summary="List approved Fixed Deposit accounts and workflow details",
)
async def branch_manager_list_approved_fd_accounts(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await approved_fixed_deposit_accounts_service.list_branch_manager_approved_accounts(
        db,
        manager,
        limit,
        offset,
    )


@router.get(
    "/super-admin/fd-accounts/approved",
    response_model=ApprovedFixedDepositAccountListOut,
    response_model_exclude_none=True,
    tags=["Super Admin Approved Fixed Deposit APIs"],
    summary="List approved Fixed Deposit accounts with workflow details",
)
async def super_admin_list_approved_fd_accounts(
    branch_code: Annotated[str | None, Query(max_length=30)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return await approved_fixed_deposit_accounts_service.list_super_admin_approved_accounts(
        db,
        branch_code,
        limit,
        offset,
    )
