from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.account_application import (
    AccountApplicationCreate,
    AccountApplicationOut,
)
from app.services import account_application_service

router = APIRouter()


@router.post(
    "/staff/savings-account-applications",
    response_model=AccountApplicationOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Staff Account Application APIs"],
)
def create_savings_account_application(
    data: AccountApplicationCreate,
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return account_application_service.create_savings_account_application(
        db,
        data,
        staff,
    )


@router.post(
    "/staff/fd-account-applications",
    response_model=AccountApplicationOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Staff Account Application APIs"],
)
def create_fixed_deposit_account_application(
    data: AccountApplicationCreate,
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return account_application_service.create_fixed_deposit_account_application(
        db,
        data,
        staff,
    )
