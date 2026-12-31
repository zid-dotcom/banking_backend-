from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.fixed_deposit_cash_workflow import (
    FixedDepositCashApplicationOut,
    FixedDepositCashManagerDecision,
)
from app.schemas.fixed_deposit_cheque_workflow import (
    FixedDepositChequeClearanceDecision,
)
from app.services import fixed_deposit_cheque_workflow_service

router = APIRouter()


@router.get(
    "/accountant/fd-cheque-applications/pending",
    response_model=list[FixedDepositCashApplicationOut],
    tags=["Branch Accountant FD Cheque APIs"],
    summary="List FD cheque applications awaiting clearance or forwarding",
)
async def accountant_list_pending_fd_cheques(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await fixed_deposit_cheque_workflow_service.list_accountant_pending(
        db,
        accountant,
    )


@router.patch(
    "/accountant/fd-cheque-applications/{application_code}/clearance",
    response_model=FixedDepositCashApplicationOut,
    tags=["Branch Accountant FD Cheque APIs"],
    summary="Record whether an FD cheque has cleared",
)
async def accountant_review_fd_cheque_clearance(
    application_code: str,
    data: FixedDepositChequeClearanceDecision,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await fixed_deposit_cheque_workflow_service.review_clearance_as_accountant(
        db,
        application_code,
        data,
        accountant,
    )


@router.patch(
    "/accountant/fd-cheque-applications/{application_code}/forward-to-district",
    response_model=FixedDepositCashApplicationOut,
    tags=["Branch Accountant FD Cheque APIs"],
    summary="Forward an unverified FD cheque to the District Accountant",
)
async def accountant_forward_fd_cheque_to_district(
    application_code: str,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await fixed_deposit_cheque_workflow_service.forward_to_district(
        db,
        application_code,
        accountant,
    )


@router.patch(
    "/accountant/fd-cheque-applications/{application_code}/forward-to-manager",
    response_model=FixedDepositCashApplicationOut,
    tags=["Branch Accountant FD Cheque APIs"],
    summary="Forward a cleared FD cheque to the Branch Manager",
)
async def accountant_forward_fd_cheque_to_manager(
    application_code: str,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await fixed_deposit_cheque_workflow_service.forward_to_manager(
        db,
        application_code,
        accountant,
    )


@router.get(
    "/district-accountant/fd-cheque-applications/pending",
    response_model=list[FixedDepositCashApplicationOut],
    tags=["District Accountant FD Cheque APIs"],
    summary="List FD cheques forwarded for District Accountant clearance",
)
async def district_accountant_list_pending_fd_cheques(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await fixed_deposit_cheque_workflow_service.list_district_pending(
        db,
        accountant,
    )


@router.patch(
    "/district-accountant/fd-cheque-applications/{application_code}/clearance",
    response_model=FixedDepositCashApplicationOut,
    tags=["District Accountant FD Cheque APIs"],
    summary="Record whether a forwarded FD cheque has cleared",
)
async def district_accountant_review_fd_cheque_clearance(
    application_code: str,
    data: FixedDepositChequeClearanceDecision,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await fixed_deposit_cheque_workflow_service.review_clearance_as_district_accountant(
        db,
        application_code,
        data,
        accountant,
    )


@router.get(
    "/branch-manager/fd-cheque-applications/pending-approval",
    response_model=list[FixedDepositCashApplicationOut],
    tags=["Branch Manager FD Cheque APIs"],
    summary="List cleared FD cheques awaiting Manager approval",
)
async def manager_list_pending_fd_cheques(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await fixed_deposit_cheque_workflow_service.list_manager_pending(
        db,
        manager,
    )


@router.patch(
    "/branch-manager/fd-cheque-applications/{application_code}/decision",
    response_model=FixedDepositCashApplicationOut,
    tags=["Branch Manager FD Cheque APIs"],
    summary="Approve or reject a cleared FD cheque application",
)
async def manager_decide_fd_cheque(
    application_code: str,
    data: FixedDepositCashManagerDecision,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await fixed_deposit_cheque_workflow_service.decide_as_manager(
        db,
        application_code,
        data,
        manager,
    )
