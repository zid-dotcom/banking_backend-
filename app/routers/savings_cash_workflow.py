from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.savings_cash_workflow import (
    CashWorkflowApplicationType,
    CashWorkflowHistoryOut,
    DistrictWorkflowApplicationType,
    SavingsCashAccountantDecision,
    SavingsCashApplicationOut,
    SavingsCashManagerDecision,
    SavingsCashReviewDecision,
    SavingsOnlinePaymentDecision,
)
from app.services import (
    fixed_deposit_workflow_history_service,
    staff_workflow_history_service,
    savings_cash_workflow_service,
)

router = APIRouter()


@router.patch(
    "/accountant/savings-account-applications/{application_code}/online-payment",
    response_model=SavingsCashApplicationOut,
    tags=["Branch Accountant Account Application APIs"],
)
async def review_savings_online_payment_as_accountant(
    application_code: str,
    data: SavingsOnlinePaymentDecision,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await savings_cash_workflow_service.review_savings_online_payment_as_accountant(
        db,
        application_code,
        data,
        accountant,
    )


@router.patch(
    "/accountant/savings-account-applications/{application_code}/forward-to-district",
    response_model=SavingsCashApplicationOut,
    tags=["Branch Accountant Account Application APIs"],
)
async def forward_savings_online_payment_to_district(
    application_code: str,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await savings_cash_workflow_service.forward_savings_online_payment_to_district(
        db,
        application_code,
        accountant,
    )


@router.get(
    "/district-accountant/savings-account-applications/pending-online",
    response_model=list[SavingsCashApplicationOut],
    tags=["District Accountant Savings Account Application APIs"],
)
async def list_district_pending_online_savings_applications(
    db: Session = Depends(get_db),
    district_accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await savings_cash_workflow_service.list_district_pending_online_savings_applications(
        db,
        district_accountant,
    )


@router.patch(
    "/district-accountant/savings-account-applications/{application_code}/online-payment",
    response_model=SavingsCashApplicationOut,
    tags=["District Accountant Savings Account Application APIs"],
)
async def review_savings_online_payment_as_district_accountant(
    application_code: str,
    data: SavingsOnlinePaymentDecision,
    db: Session = Depends(get_db),
    district_accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await savings_cash_workflow_service.review_savings_online_payment_as_district_accountant(
        db,
        application_code,
        data,
        district_accountant,
    )


@router.patch(
    "/accountant/savings-account-applications/{application_code}/forward-to-manager",
    response_model=SavingsCashApplicationOut,
    tags=["Branch Accountant Account Application APIs"],
)
async def forward_savings_online_payment_to_manager(
    application_code: str,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await savings_cash_workflow_service.forward_savings_online_payment_to_manager(
        db,
        application_code,
        accountant,
    )


@router.patch(
    "/cashier/savings-account-applications/{application_code}/cash-receipt",
    response_model=SavingsCashApplicationOut,
    tags=["Cashier Account Application APIs"],
)
async def review_savings_cash_receipt(
    application_code: str,
    data: SavingsCashReviewDecision,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return await savings_cash_workflow_service.review_savings_cash_receipt(
        db,
        application_code,
        data,
        cashier,
    )


@router.get(
    "/accountant/savings-account-applications/pending-cash",
    response_model=list[SavingsCashApplicationOut],
    tags=["Branch Accountant Account Application APIs"],
)
async def list_accountant_pending_savings_cash_applications(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await savings_cash_workflow_service.list_accountant_pending_savings_applications(
        db,
        accountant,
    )


@router.get(
    "/accountant/savings-account-applications/approved",
    response_model=list[SavingsCashApplicationOut],
    tags=["Branch Accountant Account Application APIs"],
    summary="List approved Savings applications in your branch",
    description="Includes approved applications paid by cash or online.",
)
async def list_accountant_approved_savings_applications(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await savings_cash_workflow_service.list_accountant_approved_savings_applications(
        db,
        accountant,
    )


@router.patch(
    "/accountant/savings-account-applications/{application_code}/cash-approval",
    response_model=SavingsCashApplicationOut,
    tags=["Branch Accountant Account Application APIs"],
)
async def review_savings_cash_as_accountant(
    application_code: str,
    data: SavingsCashAccountantDecision,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await savings_cash_workflow_service.review_savings_cash_as_accountant(
        db,
        application_code,
        data,
        accountant,
    )


@router.get(
    "/branch-manager/savings-account-applications/pending-approval",
    response_model=list[SavingsCashApplicationOut],
    tags=["Branch Manager Account Application APIs"],
)
async def list_manager_pending_savings_cash_applications(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await savings_cash_workflow_service.list_manager_pending_savings_applications(
        db,
        manager,
    )


@router.get(
    "/branch-manager/savings-account-applications/pending-online-approval",
    response_model=list[SavingsCashApplicationOut],
    tags=["Branch Manager Account Application APIs"],
)
async def list_manager_pending_online_savings_applications(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await savings_cash_workflow_service.list_manager_pending_online_savings_applications(
        db,
        manager,
    )


@router.patch(
    "/branch-manager/savings-account-applications/{application_code}/decision",
    response_model=SavingsCashApplicationOut,
    tags=["Branch Manager Account Application APIs"],
)
async def decide_savings_cash_application(
    application_code: str,
    data: SavingsCashManagerDecision,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await savings_cash_workflow_service.decide_savings_cash_application(
        db,
        application_code,
        data,
        manager,
    )


@router.patch(
    "/branch-manager/savings-account-applications/{application_code}/online-decision",
    response_model=SavingsCashApplicationOut,
    tags=["Branch Manager Account Application APIs"],
)
async def decide_savings_online_application(
    application_code: str,
    data: SavingsCashManagerDecision,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await savings_cash_workflow_service.decide_savings_cash_application(
        db,
        application_code,
        data,
        manager,
    )


@router.get(
    "/branch-manager/savings-account-applications/approved",
    response_model=list[SavingsCashApplicationOut],
    tags=["Branch Manager Account Application APIs"],
)
async def list_manager_approved_savings_cash_applications(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await savings_cash_workflow_service.list_manager_approved_savings_applications(
        db,
        manager,
    )


@router.get(
    "/branch-manager/savings-account-applications/approved-online",
    response_model=list[SavingsCashApplicationOut],
    tags=["Branch Manager Account Application APIs"],
)
async def list_manager_approved_online_savings_applications(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await savings_cash_workflow_service.list_manager_approved_online_savings_applications(
        db,
        manager,
    )


@router.get(
    "/cashier/workflow-history",
    response_model=list[CashWorkflowHistoryOut],
    description="Returns cash member registrations, Savings applications, share purchases, investment enrollments, and Fixed Deposit applications on which this Cashier acted. Filter by application_type and action date in Asia/Kolkata.",
    tags=["Cashier Account Application APIs"],
)
def list_cashier_workflow_history(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    application_type: Annotated[
        CashWorkflowApplicationType | None,
        Query(description="Optional filter: member_registration, savings, shares, investment, or fixed_deposit"),
    ] = None,
    from_date: Annotated[
        date | None,
        Query(description="Inclusive start date, YYYY-MM-DD"),
    ] = None,
    to_date: Annotated[
        date | None,
        Query(description="Inclusive end date, YYYY-MM-DD"),
    ] = None,
    all_dates: bool = Query(
        default=False,
        description="Set true to include all historical actions; cannot be combined with from_date or to_date.",
    ),
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return fixed_deposit_workflow_history_service.list_branch_cash_workflow_history_with_fixed_deposits(
        db,
        cashier,
        "CASHIER",
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
        application_type=application_type,
    )


@router.get(
    "/accountant/workflow-history",
    response_model=list[CashWorkflowHistoryOut],
    description="Returns member registrations, Savings applications, share purchases, investment enrollments, and Fixed Deposit applications on which this Branch Accountant acted. Filter by application_type and action date in Asia/Kolkata.",
    tags=["Branch Accountant Account Application APIs"],
)
def list_accountant_workflow_history(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    application_type: Annotated[
        CashWorkflowApplicationType | None,
        Query(description="Optional filter: member_registration, savings, shares, investment, or fixed_deposit"),
    ] = None,
    from_date: Annotated[
        date | None,
        Query(description="Inclusive start date, YYYY-MM-DD"),
    ] = None,
    to_date: Annotated[
        date | None,
        Query(description="Inclusive end date, YYYY-MM-DD"),
    ] = None,
    all_dates: bool = Query(
        default=False,
        description="Set true to include all historical actions; cannot be combined with from_date or to_date.",
    ),
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return fixed_deposit_workflow_history_service.list_branch_cash_workflow_history_with_fixed_deposits(
        db,
        accountant,
        "BRANCH_ACCOUNTANT",
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
        application_type=application_type,
    )


@router.get(
    "/district-accountant/workflow-history",
    response_model=list[CashWorkflowHistoryOut],
    description=(
        "Returns member registrations, Savings applications, share purchases, and "
        "investment enrollments on which this District Accountant acted, including "
        "full workflow audit. Filter by application_type and action date in "
        "Asia/Kolkata; optionally filter to one branch using branch_code."
    ),
    tags=["District Accountant Savings Account Application APIs"],
)
def list_district_accountant_workflow_history(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    application_type: Annotated[
        DistrictWorkflowApplicationType | None,
        Query(
            description=(
                "Optional filter: member_registration, savings, shares, or investment"
            )
        ),
    ] = None,
    from_date: Annotated[
        date | None,
        Query(description="Inclusive start date, YYYY-MM-DD"),
    ] = None,
    to_date: Annotated[
        date | None,
        Query(description="Inclusive end date, YYYY-MM-DD"),
    ] = None,
    branch_code: Annotated[
        str | None,
        Query(max_length=30, description="Optional branch code within your district"),
    ] = None,
    all_dates: bool = Query(
        default=False,
        description="Set true to include all historical actions; cannot be combined with from_date or to_date.",
    ),
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return fixed_deposit_workflow_history_service.list_district_workflow_history_with_fixed_deposits(
        db,
        accountant,
        limit,
        offset,
        from_date,
        to_date,
        branch_code,
        all_dates,
        application_type=application_type,
    )


@router.get(
    "/branch-manager/workflow-history",
    response_model=list[CashWorkflowHistoryOut],
    description="Returns member registrations, Savings applications, share purchases, investment enrollments, and Fixed Deposit applications on which this Branch Manager acted. Filter by application_type and action date in Asia/Kolkata.",
    tags=["Branch Manager Account Application APIs"],
)
def list_manager_workflow_history(
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    application_type: Annotated[
        CashWorkflowApplicationType | None,
        Query(description="Optional filter: member_registration, savings, shares, investment, or fixed_deposit"),
    ] = None,
    from_date: Annotated[
        date | None,
        Query(description="Inclusive start date, YYYY-MM-DD"),
    ] = None,
    to_date: Annotated[
        date | None,
        Query(description="Inclusive end date, YYYY-MM-DD"),
    ] = None,
    all_dates: bool = Query(
        default=False,
        description="Set true to include all historical actions; cannot be combined with from_date or to_date.",
    ),
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return fixed_deposit_workflow_history_service.list_branch_cash_workflow_history_with_fixed_deposits(
        db,
        manager,
        "BRANCH_MANAGER",
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
        application_type=application_type,
    )
