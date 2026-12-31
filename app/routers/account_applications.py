from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.models.user import User
from app.schemas.account_application import (
    AccountApplicationCreate,
    AccountApplicationOut,
    FixedDepositApplicationCreate,
    FixedDepositMemberNomineeOut,
)
from app.schemas.fixed_deposit_cash_workflow import (
    FixedDepositCashAccountantDecision,
    FixedDepositCashApplicationOut,
    FixedDepositCashierDecision,
    FixedDepositCashManagerDecision,
    FixedDepositOnlinePaymentDecision,
)
from app.schemas.savings_cash_workflow import SavingsCashApplicationOut
from app.services import (
    account_application_service,
    fixed_deposit_cash_workflow_service,
    fixed_deposit_manager_decision_service,
    fixed_deposit_online_workflow_service,
    savings_cash_workflow_service,
)

router = APIRouter()


def account_application_form(
    member_code: Annotated[str, Form(min_length=1, max_length=40)],
    scheme_code: Annotated[str, Form(min_length=1, max_length=20)],
    deposit_amount: Annotated[
        Decimal,
        Form(gt=0, max_digits=14, decimal_places=2),
    ],
    payment_method: Annotated[Literal["online", "cash"], Form()],
    nominee_name: Annotated[str, Form(min_length=2, max_length=150)],
    nominee_relationship: Annotated[
        str,
        Form(min_length=2, max_length=60),
    ],
    nominee_date_of_birth: Annotated[date, Form()],
    payment_transaction_id: Annotated[
        str | None,
        Form(
            max_length=120,
            description="Required UTR/transaction ID for online payment",
        ),
    ] = None,
    nominee_aadhaar_number: Annotated[
        str | None,
        Form(max_length=12),
    ] = None,
) -> AccountApplicationCreate:
    try:
        return AccountApplicationCreate.model_validate(
            {
                "member_code": member_code,
                "scheme_code": scheme_code,
                "deposit_amount": deposit_amount,
                "payment_method": payment_method,
                "payment_transaction_id": payment_transaction_id,
                "nominee_name": nominee_name,
                "nominee_relationship": nominee_relationship,
                "nominee_date_of_birth": nominee_date_of_birth,
                "nominee_aadhaar_number": nominee_aadhaar_number,
            }
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


def fixed_deposit_application_form(
    member_code: Annotated[str, Form(min_length=1, max_length=40)],
    scheme_code: Annotated[str, Form(min_length=1, max_length=20)],
    deposit_amount: Annotated[
        Decimal,
        Form(gt=0, max_digits=14, decimal_places=2),
    ],
    payment_method: Annotated[
        Literal["online", "cash", "savings_transfer", "cheque"],
        Form(),
    ],
    auto_renewal_requested: Annotated[bool, Form()] = False,
    nominee_source: Annotated[Literal["existing", "new"] | None, Form()] = None,
    payment_transaction_id: Annotated[
        str | None,
        Form(
            max_length=120,
            description="Required UTR/transaction ID for online payment",
        ),
    ] = None,
    savings_account_number: Annotated[
        str | None,
        Form(max_length=16),
    ] = None,
    nominee_name: Annotated[str | None, Form(max_length=150)] = None,
    nominee_relationship: Annotated[
        str | None,
        Form(max_length=60),
    ] = None,
    nominee_date_of_birth: Annotated[date | None, Form()] = None,
    nominee_aadhaar_number: Annotated[
        str | None,
        Form(max_length=12),
    ] = None,
    nominee_pan_number: Annotated[
        str | None,
        Form(max_length=10),
    ] = None,
) -> FixedDepositApplicationCreate:
    try:
        return FixedDepositApplicationCreate.model_validate(
            {
                "member_code": member_code,
                "scheme_code": scheme_code,
                "deposit_amount": deposit_amount,
                "payment_method": payment_method,
                "payment_transaction_id": payment_transaction_id,
                "savings_account_number": savings_account_number,
                "auto_renewal_requested": auto_renewal_requested,
                "nominee_source": nominee_source,
                "nominee_name": nominee_name,
                "nominee_relationship": nominee_relationship,
                "nominee_date_of_birth": nominee_date_of_birth,
                "nominee_aadhaar_number": nominee_aadhaar_number,
                "nominee_pan_number": nominee_pan_number,
            }
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc


@router.get(
    "/cashier/savings-account-applications/pending-cash",
    response_model=list[SavingsCashApplicationOut],
    tags=["Cashier Account Application APIs"],
)
async def cashier_list_pending_savings_account_applications(
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return await savings_cash_workflow_service.list_cashier_pending_savings_applications(
        db,
        cashier,
    )


@router.get(
    "/cashier/fd-account-applications/pending-cash",
    response_model=list[FixedDepositCashApplicationOut],
    tags=["Cashier Account Application APIs"],
    summary="List cash, Savings-transfer, and cheque FD applications awaiting Cashier review",
)
async def cashier_list_pending_fixed_deposit_account_applications(
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return await fixed_deposit_cash_workflow_service.list_cashier_pending(
        db,
        cashier,
    )


@router.patch(
    "/cashier/fd-account-applications/{application_code}/cash-receipt",
    response_model=FixedDepositCashApplicationOut,
    tags=["Cashier Account Application APIs"],
    summary="Verify cash, physical cheque receipt, or available Savings funds for an FD application",
)
async def review_fixed_deposit_cash_receipt(
    application_code: str,
    data: FixedDepositCashierDecision,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return await fixed_deposit_cash_workflow_service.review_cash_receipt(
        db,
        application_code,
        data,
        cashier,
    )


@router.get(
    "/accountant/fd-account-applications/pending-cash",
    response_model=list[FixedDepositCashApplicationOut],
    tags=["Branch Accountant Account Application APIs"],
    summary="List cash and Savings-transfer FD applications awaiting Accountant review",
)
async def accountant_list_pending_cash_fixed_deposit_applications(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await fixed_deposit_cash_workflow_service.list_accountant_pending(
        db,
        accountant,
    )


@router.patch(
    "/accountant/fd-account-applications/{application_code}/cash-approval",
    response_model=FixedDepositCashApplicationOut,
    tags=["Branch Accountant Account Application APIs"],
    summary="Approve or return a Cashier-verified FD payment",
)
async def review_fixed_deposit_cash_as_accountant(
    application_code: str,
    data: FixedDepositCashAccountantDecision,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await fixed_deposit_cash_workflow_service.review_cash_as_accountant(
        db,
        application_code,
        data,
        accountant,
    )


@router.get(
    "/branch-manager/fd-account-applications/pending-approval",
    response_model=list[FixedDepositCashApplicationOut],
    tags=["Branch Manager Account Application APIs"],
    summary="List cash and Savings-transfer FD applications awaiting Manager approval",
)
async def manager_list_pending_cash_fixed_deposit_applications(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await fixed_deposit_cash_workflow_service.list_manager_pending(
        db,
        manager,
    )


@router.patch(
    "/branch-manager/fd-account-applications/{application_code}/decision",
    response_model=FixedDepositCashApplicationOut,
    tags=["Branch Manager Account Application APIs"],
    summary="Approve or reject an Accountant-reviewed cash FD application",
)
async def decide_cash_fixed_deposit_application(
    application_code: str,
    data: FixedDepositCashManagerDecision,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await fixed_deposit_manager_decision_service.decide_as_manager(
        db, application_code, data, manager
    )


@router.patch(
    "/branch-manager/fd-account-applications/{application_code}/savings-transfer-decision",
    response_model=FixedDepositCashApplicationOut,
    tags=["Branch Manager Account Application APIs"],
    summary="Approve or reject an FD funded from the member's Savings account",
)
async def decide_savings_transfer_fixed_deposit_application(
    application_code: str,
    data: FixedDepositCashManagerDecision,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await fixed_deposit_manager_decision_service.decide_as_manager(
        db,
        application_code,
        data,
        manager,
        payment_method="savings_transfer",
    )


@router.get(
    "/accountant/savings-account-applications/pending-online",
    response_model=list[SavingsCashApplicationOut],
    tags=["Branch Accountant Account Application APIs"],
)
async def accountant_list_pending_online_savings_account_applications(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await savings_cash_workflow_service.list_accountant_pending_online_savings_applications(
        db,
        accountant,
    )


@router.get(
    "/accountant/fd-account-applications/pending-online",
    response_model=list[FixedDepositCashApplicationOut],
    tags=["Branch Accountant Account Application APIs"],
)
async def accountant_list_pending_online_fixed_deposit_account_applications(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await fixed_deposit_online_workflow_service.list_accountant_pending_online(
        db, accountant
    )


@router.patch(
    "/accountant/fd-account-applications/{application_code}/online-payment",
    response_model=FixedDepositCashApplicationOut,
    tags=["Branch Accountant Account Application APIs"],
    summary="Verify an online Fixed Deposit payment",
)
async def review_online_fixed_deposit_payment_as_accountant(
    application_code: str,
    data: FixedDepositOnlinePaymentDecision,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await fixed_deposit_online_workflow_service.review_online_as_accountant(
        db,
        application_code,
        data,
        accountant,
    )


@router.patch(
    "/accountant/fd-account-applications/{application_code}/forward-to-district",
    response_model=FixedDepositCashApplicationOut,
    tags=["Branch Accountant Account Application APIs"],
    summary="Forward an online Fixed Deposit payment for District verification",
)
async def forward_online_fixed_deposit_to_district(
    application_code: str,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await fixed_deposit_online_workflow_service.forward_online_to_district(
        db,
        application_code,
        accountant,
    )


@router.get(
    "/district-accountant/fd-account-applications/pending-online",
    response_model=list[FixedDepositCashApplicationOut],
    tags=["District Accountant Account Application APIs"],
    summary="List online Fixed Deposit payments awaiting District verification",
)
async def district_list_pending_online_fixed_deposit_applications(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await fixed_deposit_online_workflow_service.list_district_pending_online(
        db,
        accountant,
    )


@router.patch(
    "/district-accountant/fd-account-applications/{application_code}/online-payment",
    response_model=FixedDepositCashApplicationOut,
    tags=["District Accountant Account Application APIs"],
    summary="Verify an online Fixed Deposit payment",
)
async def review_online_fixed_deposit_payment_as_district_accountant(
    application_code: str,
    data: FixedDepositOnlinePaymentDecision,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await fixed_deposit_online_workflow_service.review_online_as_district_accountant(
        db,
        application_code,
        data,
        accountant,
    )


@router.patch(
    "/accountant/fd-account-applications/{application_code}/forward-to-manager",
    response_model=FixedDepositCashApplicationOut,
    tags=["Branch Accountant Account Application APIs"],
    summary="Forward a credited online Fixed Deposit payment to the Manager",
)
async def forward_online_fixed_deposit_to_manager(
    application_code: str,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await fixed_deposit_online_workflow_service.forward_online_to_manager(
        db,
        application_code,
        accountant,
    )


@router.get(
    "/branch-manager/fd-account-applications/pending-online-approval",
    response_model=list[FixedDepositCashApplicationOut],
    tags=["Branch Manager Account Application APIs"],
    summary="List online Fixed Deposit applications awaiting Manager approval",
)
async def manager_list_pending_online_fixed_deposit_applications(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await fixed_deposit_online_workflow_service.list_manager_pending_online(
        db,
        manager,
    )


@router.patch(
    "/branch-manager/fd-account-applications/{application_code}/online-decision",
    response_model=FixedDepositCashApplicationOut,
    tags=["Branch Manager Account Application APIs"],
    summary="Approve or reject an Accountant-forwarded online Fixed Deposit",
)
async def decide_online_fixed_deposit_application(
    application_code: str,
    data: FixedDepositCashManagerDecision,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await fixed_deposit_online_workflow_service.decide_online_as_manager(
        db,
        application_code,
        data,
        manager,
    )


@router.get(
    "/staff/savings-account-applications/pending",
    response_model=list[SavingsCashApplicationOut],
    tags=["Staff Account Application APIs"],
)
async def list_pending_savings_account_applications(
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return await savings_cash_workflow_service.list_branch_pending_savings_applications(
        db,
        staff,
    )


@router.post(
    "/staff/savings-account-applications",
    response_model=AccountApplicationOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Staff Account Application APIs"],
)
async def create_savings_account_application(
    data: AccountApplicationCreate = Depends(account_application_form),
    payment_screenshot: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return await account_application_service.create_savings_account_application(
        db,
        data,
        staff,
        payment_screenshot,
    )


@router.get(
    "/staff/fd-account-applications/pending",
    response_model=list[AccountApplicationOut],
    tags=["Staff Account Application APIs"],
)
async def list_pending_fixed_deposit_account_applications(
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return await account_application_service.list_pending_fixed_deposit_account_applications(
        db,
        staff,
    )


@router.post(
    "/staff/fd-account-applications",
    response_model=AccountApplicationOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Staff Account Application APIs"],
    summary="Submit an FD purchase application for a member",
    description=(
        "Online payment requires a UTR/transaction ID and payment proof image. "
        "Savings-to-FD funding requires the member's Savings account number; "
        "the balance is checked by the Cashier and debited only on final "
        "Branch Manager approval. "
        "Choose the registered nominee or provide a new nominee with Aadhaar "
        "front/back images. Auto-renewal is a member opt-in when allowed by the "
        "scheme; interest payout frequency is fixed by the selected scheme."
    ),
)
async def create_fixed_deposit_account_application(
    data: FixedDepositApplicationCreate = Depends(fixed_deposit_application_form),
    payment_screenshot: UploadFile | None = File(
        default=None,
        description="Required proof image for online payment",
    ),
    nominee_aadhaar_front: UploadFile | None = File(
        default=None,
        description="Required when submitting a new nominee",
    ),
    nominee_aadhaar_back: UploadFile | None = File(
        default=None,
        description="Required when submitting a new nominee",
    ),
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return await account_application_service.create_fixed_deposit_account_application(
        db,
        data,
        staff,
        payment_screenshot,
        nominee_aadhaar_front,
        nominee_aadhaar_back,
    )


@router.get(
    "/staff/fd-account-applications/member/{member_code}/nominee",
    response_model=FixedDepositMemberNomineeOut,
    tags=["Staff Account Application APIs"],
    summary="Get an approved member's registered nominee for an FD application",
)
async def get_fixed_deposit_member_nominee(
    member_code: str,
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return await account_application_service.get_fixed_deposit_member_nominee(
        db,
        staff,
        member_code,
    )
