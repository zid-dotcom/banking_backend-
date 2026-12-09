import logging
import re

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.account_product_code import AccountProductCode, AccountProductType
from app.models.user import User
from app.schemas.account_product_code import (
    AccountProductCodeCreate,
    AccountProductCodeOut,
    AccountProductTypeCreate,
    AccountProductTypeOut,
)

logger = logging.getLogger(__name__)


def _to_out(code: AccountProductCode) -> AccountProductCodeOut:
    return AccountProductCodeOut(
        id=code.id,
        product_type=code.product_type,
        bank_code=code.bank_code,
        created_by=code.created_by,
        created_at=code.created_at,
    )


def _product_type_to_out(
    product_type: AccountProductType,
) -> AccountProductTypeOut:
    return AccountProductTypeOut(
        id=product_type.id,
        product_type=product_type.product_type,
        display_name=product_type.display_name,
        created_by=product_type.created_by,
        created_at=product_type.created_at,
    )


def create_account_product_type(
    db: Session,
    data: AccountProductTypeCreate,
    created_by: User,
) -> AccountProductTypeOut:
    product_type_code = data.product_type
    if product_type_code is None:
        product_type_code = re.sub(
            r"[^a-z0-9]+",
            "_",
            data.display_name.lower(),
        ).strip("_")
        if product_type_code and product_type_code[0].isdigit():
            product_type_code = f"product_{product_type_code}"
        if not re.fullmatch(r"[a-z][a-z0-9_]{1,29}", product_type_code):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Could not generate a valid product type code from display_name; "
                "provide product_type explicitly",
            )

    if (
        db.query(AccountProductType.id)
        .filter(AccountProductType.product_type == product_type_code)
        .first()
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Product type {product_type_code} already exists",
        )

    product_type = AccountProductType(
        product_type=product_type_code,
        display_name=data.display_name,
        created_by=created_by.id,
    )
    db.add(product_type)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Product type was created concurrently; reload and retry",
        ) from exc
    db.refresh(product_type)
    return _product_type_to_out(product_type)


def list_account_product_types(db: Session) -> list[AccountProductTypeOut]:
    product_types = (
        db.query(AccountProductType)
        .order_by(AccountProductType.id)
        .all()
    )
    return [_product_type_to_out(product_type) for product_type in product_types]


def create_account_product_code(
    db: Session,
    data: AccountProductCodeCreate,
    created_by: User,
) -> AccountProductCodeOut:
    if (
        db.query(AccountProductType.id)
        .filter(AccountProductType.product_type == data.product_type)
        .first()
        is None
    ):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Unknown product type; load the available account product types and retry",
        )

    if (
        db.query(AccountProductCode.id)
        .filter(AccountProductCode.product_type == data.product_type)
        .first()
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"A bank code is already configured for {data.product_type}",
        )
    if (
        db.query(AccountProductCode.id)
        .filter(AccountProductCode.bank_code == data.bank_code)
        .first()
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Bank code {data.bank_code} is already assigned to another product",
        )

    code = AccountProductCode(
        product_type=data.product_type,
        bank_code=data.bank_code,
        created_by=created_by.id,
    )
    db.add(code)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Product type or bank code was configured concurrently; reload and retry",
        ) from exc
    db.refresh(code)
    return _to_out(code)


def list_account_product_codes(db: Session) -> list[AccountProductCodeOut]:
    codes = db.query(AccountProductCode).order_by(AccountProductCode.bank_code).all()
    return [_to_out(code) for code in codes]
