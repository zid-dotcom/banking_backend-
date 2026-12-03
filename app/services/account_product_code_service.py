import logging

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.account_product_code import AccountProductCode
from app.models.user import User
from app.schemas.account_product_code import (
    AccountProductCodeCreate,
    AccountProductCodeOut,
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


def create_account_product_code(
    db: Session,
    data: AccountProductCodeCreate,
    created_by: User,
) -> AccountProductCodeOut:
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
