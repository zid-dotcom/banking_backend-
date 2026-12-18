from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.branch_bank_balance import (
    BranchBankBalanceOut,
    BranchBankCreditCreate,
    BranchBankOutflowCreate,
    BranchBankOutflowOut,
)
from app.services import branch_bank_balance_service, branch_bank_outflow_service

router = APIRouter()


@router.post(
    "/super-admin/branches/{branch_code}/bank-balance/credits",
    response_model=BranchBankBalanceOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin Branch Bank Balance APIs"],
    summary="Credit a branch bank balance",
    description=(
        "Adds the submitted amount to the current branch balance; it does not replace "
        "the balance. Zero is allowed. The response includes the credit history."
    ),
)
def credit_branch_bank_balance(
    branch_code: Annotated[str, Path(min_length=1, max_length=30)],
    data: BranchBankCreditCreate,
    db: Session = Depends(get_db),
    super_admin: User = Depends(require_roles("SUPER_ADMIN")),
):
    return branch_bank_balance_service.credit_branch_bank_account(
        db,
        branch_code,
        data,
        super_admin,
    )


@router.post(
    "/accountant/branch-bank-balance/outflows",
    response_model=BranchBankOutflowOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Branch Accountant Bank Balance APIs"],
    summary="Record a completed branch bank outflow",
    description=(
        "Records an externally completed transfer or expense and immediately debits "
        "the branch ledger. This endpoint does not initiate a bank transfer. All "
        "branch cash days must be closed before an outflow can be recorded."
    ),
)
def submit_accountant_branch_bank_outflow(
    data: BranchBankOutflowCreate,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_bank_outflow_service.submit_branch_bank_outflow(
        db,
        accountant,
        data,
    )


@router.get(
    "/super-admin/branches/{branch_code}/bank-balance",
    response_model=BranchBankBalanceOut,
    tags=["Super Admin Branch Bank Balance APIs"],
    summary="View a branch bank balance and credit history",
)
def get_super_admin_branch_bank_balance(
    branch_code: Annotated[str, Path(min_length=1, max_length=30)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    _=Depends(require_roles("SUPER_ADMIN")),
):
    return branch_bank_balance_service.get_super_admin_branch_bank_balance(
        db,
        branch_code,
        limit,
        offset,
    )


@router.get(
    "/accountant/branch-bank-balance",
    response_model=BranchBankBalanceOut,
    tags=["Branch Accountant Bank Balance APIs"],
    summary="View this branch's bank balance and credit history",
)
def get_accountant_branch_bank_balance(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_bank_balance_service.get_staff_branch_bank_balance(
        db,
        accountant,
        "BRANCH_ACCOUNTANT",
        limit,
        offset,
    )


@router.get(
    "/branch-manager/branch-bank-balance",
    response_model=BranchBankBalanceOut,
    tags=["Branch Manager Bank Balance APIs"],
    summary="View this branch's bank balance and credit history",
)
def get_manager_branch_bank_balance(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return branch_bank_balance_service.get_staff_branch_bank_balance(
        db,
        manager,
        "BRANCH_MANAGER",
        limit,
        offset,
    )
