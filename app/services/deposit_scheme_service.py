from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.deposit_scheme import DepositScheme
from app.models.user import User
from app.schemas.deposit_scheme import (
    DepositSchemeCreate,
    DepositSchemeOut,
    DepositSchemeStatusUpdate,
    DepositSchemeUpdate,
)
from app.services.scheme_code_service import next_scheme_code


def _to_out(scheme: DepositScheme) -> DepositSchemeOut:
    return DepositSchemeOut(
        id=scheme.id,
        code=scheme.code,
        name=scheme.name,
        description=scheme.description,
        min_amount=scheme.min_amount,
        max_amount=scheme.max_amount,
        term_months=scheme.term_months,
        annual_interest_rate=scheme.annual_interest_rate,
        interest_method=scheme.interest_method,
        interest_payout_frequency=scheme.interest_payout_frequency,
        early_withdrawal_allowed=scheme.early_withdrawal_allowed,
        early_withdrawal_penalty_percent=scheme.early_withdrawal_penalty_percent,
        auto_renewal_allowed=scheme.auto_renewal_allowed,
        loan_against_deposit_allowed=scheme.loan_against_deposit_allowed,
        nominee_facility=scheme.nominee_facility,
        status=scheme.status,
    )


def create_deposit_scheme(
    db: Session,
    data: DepositSchemeCreate,
    created_by: User,
) -> DepositSchemeOut:
    scheme = DepositScheme(
        code=next_scheme_code(db, DepositScheme, "FD"),
        **data.model_dump(),
        status="inactive",
        created_by=created_by.id,
    )
    db.add(scheme)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Generated deposit-scheme code conflicts with another scheme; retry the request",
        ) from exc
    db.refresh(scheme)
    return _to_out(scheme)


def list_deposit_schemes(db: Session) -> list[DepositSchemeOut]:
    schemes = db.query(DepositScheme).order_by(DepositScheme.id).all()
    return [_to_out(scheme) for scheme in schemes]


def update_deposit_scheme(
    db: Session,
    code: str,
    data: DepositSchemeUpdate,
) -> DepositSchemeOut:
    scheme = (
        db.query(DepositScheme)
        .filter(DepositScheme.code == code)
        .with_for_update()
        .first()
    )
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Deposit scheme not found")
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No deposit-scheme fields provided")
    if any(value is None for key, value in changes.items() if key != "description"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Scheme fields cannot be null")

    values = {
        field: getattr(scheme, field)
        for field in DepositSchemeCreate.model_fields
    }
    values.update(changes)
    try:
        validated = DepositSchemeCreate.model_validate(values)
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=exc.errors()) from exc
    for field, value in validated.model_dump().items():
        setattr(scheme, field, value)
    db.commit()
    db.refresh(scheme)
    return _to_out(scheme)


def update_deposit_scheme_status(
    db: Session,
    code: str,
    data: DepositSchemeStatusUpdate,
) -> DepositSchemeOut:
    scheme = db.query(DepositScheme).filter(DepositScheme.code == code).first()
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Deposit scheme not found")
    scheme.status = data.status
    db.commit()
    db.refresh(scheme)
    return _to_out(scheme)


def deactivate_deposit_scheme(db: Session, code: str) -> DepositSchemeOut:
    scheme = db.query(DepositScheme).filter(DepositScheme.code == code).first()
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Deposit scheme not found")
    scheme.status = "inactive"
    db.commit()
    db.refresh(scheme)
    return _to_out(scheme)
