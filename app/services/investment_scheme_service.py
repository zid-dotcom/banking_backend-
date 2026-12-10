from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.investment_scheme import InvestmentScheme
from app.models.user import User
from app.schemas.investment_scheme import (
    InvestmentSchemeCreate,
    InvestmentSchemeOut,
    InvestmentSchemeStatusUpdate,
    InvestmentSchemeUpdate,
)
from app.services.scheme_code_service import next_scheme_code


def _to_out(scheme: InvestmentScheme) -> InvestmentSchemeOut:
    return InvestmentSchemeOut(
        id=scheme.id,
        code=scheme.code,
        name=scheme.name,
        description=scheme.description,
        daily_amount=scheme.daily_amount,
        weekly_amount=scheme.weekly_amount,
        monthly_amount=scheme.monthly_amount,
        term_months=scheme.term_months,
        annual_interest_rate=scheme.annual_interest_rate,
        interest_method=scheme.interest_method,
        early_withdrawal_allowed=scheme.early_withdrawal_allowed,
        early_withdrawal_penalty_percent=scheme.early_withdrawal_penalty_percent,
        status=scheme.status,
    )


def create_investment_scheme(
    db: Session,
    data: InvestmentSchemeCreate,
    created_by: User,
) -> InvestmentSchemeOut:
    scheme = InvestmentScheme(
        code=next_scheme_code(db, InvestmentScheme, "INV"),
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
            "Generated investment-scheme code conflicts with another scheme; retry the request",
        ) from exc
    db.refresh(scheme)
    return _to_out(scheme)


def list_investment_schemes(
    db: Session,
    active_only: bool = False,
) -> list[InvestmentSchemeOut]:
    query = db.query(InvestmentScheme)
    if active_only:
        query = query.filter(InvestmentScheme.status == "active")
    schemes = query.order_by(InvestmentScheme.id).all()
    return [_to_out(scheme) for scheme in schemes]


def update_investment_scheme(
    db: Session,
    code: str,
    data: InvestmentSchemeUpdate,
) -> InvestmentSchemeOut:
    scheme = (
        db.query(InvestmentScheme)
        .filter(InvestmentScheme.code == code)
        .with_for_update()
        .first()
    )
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Investment scheme not found")
    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No investment-scheme fields provided")
    if any(value is None for key, value in changes.items() if key != "description"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Scheme fields cannot be null")

    values = {
        field: getattr(scheme, field)
        for field in InvestmentSchemeCreate.model_fields
    }
    values.update(changes)
    try:
        validated = InvestmentSchemeCreate.model_validate(values)
    except ValidationError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail=exc.errors()) from exc
    for field, value in validated.model_dump().items():
        setattr(scheme, field, value)
    db.commit()
    db.refresh(scheme)
    return _to_out(scheme)


def update_investment_scheme_status(
    db: Session,
    code: str,
    data: InvestmentSchemeStatusUpdate,
) -> InvestmentSchemeOut:
    scheme = db.query(InvestmentScheme).filter(InvestmentScheme.code == code).first()
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Investment scheme not found")
    scheme.status = data.status
    db.commit()
    db.refresh(scheme)
    return _to_out(scheme)


def deactivate_investment_scheme(db: Session, code: str) -> InvestmentSchemeOut:
    scheme = db.query(InvestmentScheme).filter(InvestmentScheme.code == code).first()
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Investment scheme not found")
    scheme.status = "inactive"
    db.commit()
    db.refresh(scheme)
    return _to_out(scheme)
