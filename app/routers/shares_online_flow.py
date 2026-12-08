from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.share import ShareManagerDecision
from app.schemas.share_online_workflow import (
    ShareOnlinePaymentDecision,
    ShareOnlineWorkflowOut,
)
from app.services import share_online_workflow_service

router = APIRouter(
    prefix="/shares/online",
    tags=["Share Online Workflow APIs"],
)


@router.get(
    "/accountant/pending",
    response_model=list[ShareOnlineWorkflowOut],
    summary="List online share purchases awaiting Branch Accountant action",
)
async def list_accountant_pending_online_shares(
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
    db: Session = Depends(get_db),
):
    return await share_online_workflow_service.list_accountant_pending_online_shares(
        db,
        accountant,
    )


@router.get(
    "/accountant/pending-manager-forward",
    response_model=list[ShareOnlineWorkflowOut],
    summary="List credited online share purchases ready to forward to the Branch Manager",
)
async def list_accountant_pending_manager_forward_online_shares(
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
    db: Session = Depends(get_db),
):
    return await (
        share_online_workflow_service.list_accountant_pending_manager_forward_online_shares(
            db,
            accountant,
        )
    )


@router.patch(
    "/accountant/{share_id}/payment",
    response_model=ShareOnlineWorkflowOut,
    summary="Verify online share payment as Branch Accountant",
)
async def review_online_share_as_accountant(
    share_id: int,
    data: ShareOnlinePaymentDecision,
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
    db: Session = Depends(get_db),
):
    return await share_online_workflow_service.review_online_share_as_accountant(
        db,
        share_id,
        data,
        accountant,
    )


@router.patch(
    "/accountant/{share_id}/forward-to-district",
    response_model=ShareOnlineWorkflowOut,
    summary="Forward online share purchase to District Accountant",
)
async def forward_online_share_to_district(
    share_id: int,
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
    db: Session = Depends(get_db),
):
    return await share_online_workflow_service.forward_online_share_to_district(
        db,
        share_id,
        accountant,
    )


@router.get(
    "/district-accountant/pending",
    response_model=list[ShareOnlineWorkflowOut],
    summary="List online share purchases awaiting District Accountant verification",
)
async def list_district_pending_online_shares(
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
    db: Session = Depends(get_db),
):
    return await share_online_workflow_service.list_district_pending_online_shares(
        db,
        accountant,
    )


@router.patch(
    "/district-accountant/{share_id}/payment",
    response_model=ShareOnlineWorkflowOut,
    summary="Verify online share payment as District Accountant",
)
async def review_online_share_as_district_accountant(
    share_id: int,
    data: ShareOnlinePaymentDecision,
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
    db: Session = Depends(get_db),
):
    return await share_online_workflow_service.review_online_share_as_district_accountant(
        db,
        share_id,
        data,
        accountant,
    )


@router.patch(
    "/accountant/{share_id}/forward-to-manager",
    response_model=ShareOnlineWorkflowOut,
    summary="Forward credited online share purchase to Branch Manager",
)
async def forward_online_share_to_manager(
    share_id: int,
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
    db: Session = Depends(get_db),
):
    return await share_online_workflow_service.forward_online_share_to_manager(
        db,
        share_id,
        accountant,
    )


@router.get(
    "/branch-manager/pending-approval",
    response_model=list[ShareOnlineWorkflowOut],
    summary="List online share purchases awaiting Branch Manager approval",
)
async def list_manager_pending_online_shares(
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
    db: Session = Depends(get_db),
):
    return await share_online_workflow_service.list_manager_pending_online_shares(
        db,
        manager,
    )


@router.patch(
    "/branch-manager/{share_id}/decision",
    response_model=ShareOnlineWorkflowOut,
    summary="Approve or reject an online share purchase",
)
async def decide_online_share_purchase(
    share_id: int,
    data: ShareManagerDecision,
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
    db: Session = Depends(get_db),
):
    return await share_online_workflow_service.decide_online_share_purchase(
        db,
        share_id,
        data,
        manager,
    )
