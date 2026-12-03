from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.account_product_code import (
    AccountProductCodeCreate,
    AccountProductCodeOut,
)
from app.services import account_product_code_service

router = APIRouter()


@router.post(
    "/superadmin/account-product-codes",
    response_model=AccountProductCodeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin Account Number Settings"],
    summary="Set a product bank code",
    description=(
        "**Allowed role:** SUPER_ADMIN. A product bank code can be configured only once "
        "and cannot be changed or deleted. Use two digits, for example Savings `01`, "
        "Fixed Deposit `02`, or Recurring Deposit `03`."
    ),
)
def superadmin_create_account_product_code(
    data: AccountProductCodeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles()),
):
    return account_product_code_service.create_account_product_code(
        db,
        data,
        created_by=user,
    )


@router.get(
    "/superadmin/account-product-codes",
    response_model=list[AccountProductCodeOut],
    tags=["Super Admin Account Number Settings"],
    summary="List configured product bank codes",
    description="**Allowed role:** SUPER_ADMIN.",
)
def superadmin_list_account_product_codes(
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return account_product_code_service.list_account_product_codes(db)
