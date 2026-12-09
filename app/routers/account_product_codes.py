from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.account_product_code import (
    AccountProductCodeCreate,
    AccountProductCodeOut,
    AccountProductTypeCreate,
    AccountProductTypeOut,
)
from app.services import account_product_code_service

router = APIRouter()


@router.post(
    "/superadmin/account-product-types",
    response_model=AccountProductTypeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin Account Number Settings"],
    summary="Create an account product type",
    description=(
        "**Allowed role:** SUPER_ADMIN. New product types are available in the "
        "bank-code configuration dropdown. `product_type` is optional and is "
        "generated from `display_name` when omitted. Existing account-opening "
        "flows are unchanged."
    ),
)
def superadmin_create_account_product_type(
    data: AccountProductTypeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles()),
):
    return account_product_code_service.create_account_product_type(
        db,
        data,
        created_by=user,
    )


@router.get(
    "/superadmin/account-product-types",
    response_model=list[AccountProductTypeOut],
    tags=["Super Admin Account Number Settings"],
    summary="List account product types for bank-code configuration",
    description="**Allowed role:** SUPER_ADMIN.",
)
def superadmin_list_account_product_types(
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return account_product_code_service.list_account_product_types(db)


@router.post(
    "/superadmin/account-product-codes",
    response_model=AccountProductCodeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin Account Number Settings"],
    summary="Set a product bank code",
    description=(
        "**Allowed role:** SUPER_ADMIN. Select a product type from "
        "`GET /superadmin/account-product-types`. A product bank code can be "
        "configured only once and cannot be changed or deleted. Use two digits."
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
