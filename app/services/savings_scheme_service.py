from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.savings_scheme import SavingsScheme
from app.models.user import User
from app.schemas.savings_scheme import (
    SavingsSchemeCreate,
    SavingsSchemeOut,
    SavingsSchemeStatusUpdate,
    SavingsSchemeUpdate,
)
from app.services.scheme_code_service import next_scheme_code


def _to_out(scheme: SavingsScheme) -> SavingsSchemeOut:
    return SavingsSchemeOut(
        id=scheme.id,
        code=scheme.code,
        name=scheme.name,
        description=scheme.description,
        min_opening_balance=scheme.min_opening_balance,
        minimum_maintained_balance=scheme.minimum_maintained_balance,
        annual_interest_rate=scheme.annual_interest_rate,
        status=scheme.status,
    )


def create_savings_scheme(
    db: Session,
    data: SavingsSchemeCreate,
    created_by: User,
) -> SavingsSchemeOut:
    scheme = SavingsScheme(
        code=next_scheme_code(db, SavingsScheme, "SAV"),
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
            "Generated savings-scheme code conflicts with another scheme; retry the request",
        ) from exc
    db.refresh(scheme)
    return _to_out(scheme)


def list_savings_schemes(db: Session) -> list[SavingsSchemeOut]:
    schemes = db.query(SavingsScheme).order_by(SavingsScheme.id).all()
    return [_to_out(scheme) for scheme in schemes]


def get_savings_scheme(db: Session, code: str) -> SavingsSchemeOut:
    scheme = db.query(SavingsScheme).filter(SavingsScheme.code == code).first()
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Savings scheme not found")
    return _to_out(scheme)


def update_savings_scheme(
    db: Session,
    code: str,
    data: SavingsSchemeUpdate,
) -> SavingsSchemeOut:
    scheme = (
        db.query(SavingsScheme)
        .filter(SavingsScheme.code == code)
        .with_for_update()
        .first()
    )
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Savings scheme not found")

    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No savings-scheme fields provided")
    if any(value is None for key, value in changes.items() if key != "description"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Scheme fields cannot be null")

    values = {
        field: getattr(scheme, field)
        for field in SavingsSchemeCreate.model_fields
    }
    values.update(changes)
    try:
        validated = SavingsSchemeCreate.model_validate(values)
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=exc.errors()) from exc

    for field, value in validated.model_dump().items():
        setattr(scheme, field, value)
    db.commit()
    db.refresh(scheme)
    return _to_out(scheme)


def update_savings_scheme_status(
    db: Session,
    code: str,
    data: SavingsSchemeStatusUpdate,
) -> SavingsSchemeOut:
    scheme = db.query(SavingsScheme).filter(SavingsScheme.code == code).first()
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Savings scheme not found")
    scheme.status = data.status
    db.commit()
    db.refresh(scheme)
    return _to_out(scheme)


def deactivate_savings_scheme(db: Session, code: str) -> SavingsSchemeOut:
    scheme = db.query(SavingsScheme).filter(SavingsScheme.code == code).first()
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Savings scheme not found")
    scheme.status = "inactive"
    db.commit()
    db.refresh(scheme)
    return _to_out(scheme)
