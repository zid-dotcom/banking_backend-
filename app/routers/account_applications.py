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
)
from app.schemas.savings_cash_workflow import SavingsCashApplicationOut
from app.services import account_application_service, savings_cash_workflow_service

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
        Form(max_length=120),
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
    response_model=list[AccountApplicationOut],
    tags=["Cashier Account Application APIs"],
)
async def cashier_list_pending_fixed_deposit_account_applications(
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return await account_application_service.list_cash_pending_fixed_deposit_account_applications(
        db,
        cashier,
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
    response_model=list[AccountApplicationOut],
    tags=["Branch Accountant Account Application APIs"],
)
async def accountant_list_pending_online_fixed_deposit_account_applications(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await account_application_service.list_online_pending_fixed_deposit_account_applications(
        db,
        accountant,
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
)
async def create_fixed_deposit_account_application(
    data: AccountApplicationCreate = Depends(account_application_form),
    payment_screenshot: UploadFile | None = File(default=None),
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return await account_application_service.create_fixed_deposit_account_application(
        db,
        data,
        staff,
        payment_screenshot,
    )
