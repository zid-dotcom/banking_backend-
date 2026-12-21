from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Path, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.branch_bank_balance import (
    BranchBankBalanceOut,
    BranchBankCreditCreate,
    BranchBankOutflowCreate,
    BranchBankOutflowDecision,
    BranchBankOutflowListOut,
    BranchBankOutflowPaymentProofOut,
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
    summary="Submit a branch bank outflow for approval",
    description=(
        "Submits an outflow for Branch Manager approval. The bank ledger is debited "
        "only after approval. A payment proof image is required. This endpoint does "
        "not initiate a bank transfer."
    ),
)
async def submit_accountant_branch_bank_outflow(
    data: Annotated[BranchBankOutflowCreate, Form()],
    payment_proof: Annotated[
        UploadFile,
        File(description="Required payment proof image (PNG, JPEG, or WebP; max 5 MB)"),
    ],
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await branch_bank_outflow_service.submit_branch_bank_outflow(
        db,
        accountant,
        data,
        payment_proof,
    )


@router.get(
    "/accountant/branch-bank-balance/outflows",
    response_model=BranchBankOutflowListOut,
    tags=["Branch Accountant Bank Balance APIs"],
    summary="List branch bank outflow workflows",
)
def list_accountant_branch_bank_outflows(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    outflow_status: Annotated[
        Literal["pending", "approved", "rejected"] | None,
        Query(alias="status"),
    ] = None,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_bank_outflow_service.list_branch_bank_outflows(
        db, accountant, "BRANCH_ACCOUNTANT", limit, offset, outflow_status
    )


@router.get(
    "/branch-manager/branch-bank-balance/outflows",
    response_model=BranchBankOutflowListOut,
    tags=["Branch Manager Bank Balance APIs"],
    summary="List branch bank outflow workflows",
)
def list_manager_branch_bank_outflows(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    outflow_status: Annotated[
        Literal["pending", "approved", "rejected"] | None,
        Query(alias="status"),
    ] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return branch_bank_outflow_service.list_branch_bank_outflows(
        db, manager, "BRANCH_MANAGER", limit, offset, outflow_status
    )


@router.get(
    "/cashier/branch-bank-balance/outflows",
    response_model=BranchBankOutflowListOut,
    tags=["Cashier Daily Cash APIs"],
    summary="List branch bank outflow workflows",
)
def list_cashier_branch_bank_outflows(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    outflow_status: Annotated[
        Literal["pending", "approved", "rejected"] | None,
        Query(alias="status"),
    ] = None,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_bank_outflow_service.list_branch_bank_outflows(
        db, cashier, "CASHIER", limit, offset, outflow_status
    )


@router.get(
    "/branch-bank-balance/outflows/{outflow_id}/payment-proof",
    response_model=BranchBankOutflowPaymentProofOut,
    tags=["Branch Bank Outflow APIs"],
    summary="Get a short-lived URL for an outflow payment proof",
)
async def get_branch_bank_outflow_payment_proof(
    outflow_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    staff: User = Depends(
        require_roles("BRANCH_ACCOUNTANT", "BRANCH_MANAGER", "CASHIER")
    ),
):
    download_url = (
        await branch_bank_outflow_service.get_branch_bank_outflow_payment_proof_url(
            db,
            staff,
            outflow_id,
        )
    )
    return BranchBankOutflowPaymentProofOut(
        payment_proof_url=download_url,
        expires_in_seconds=300,
    )


@router.patch(
    "/branch-manager/branch-bank-balance/outflows/{outflow_id}/decision",
    response_model=BranchBankOutflowOut,
    tags=["Branch Manager Bank Balance APIs"],
    summary="Approve or reject an Accountant bank outflow",
)
def decide_manager_branch_bank_outflow(
    outflow_id: Annotated[int, Path(gt=0)],
    data: BranchBankOutflowDecision,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return branch_bank_outflow_service.decide_branch_bank_outflow(
        db, manager, outflow_id, data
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


@router.get(
    "/cashier/branch-bank-balance",
    response_model=BranchBankBalanceOut,
    tags=["Cashier Daily Cash APIs"],
    summary="View this branch's bank balance and transaction history",
)
def get_cashier_branch_bank_balance(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_bank_balance_service.get_staff_branch_bank_balance(
        db,
        cashier,
        "CASHIER",
        limit,
        offset,
    )
