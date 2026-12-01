import re

from fastapi import HTTPException, status
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.loan_scheme import LoanScheme
from app.models.user import User
from app.schemas.loan_scheme import (
    LoanSchemeCreate,
    LoanSchemeOut,
    LoanSchemeStatusUpdate,
    LoanSchemeUpdate,
)


def _to_out(scheme: LoanScheme) -> LoanSchemeOut:
    return LoanSchemeOut(
        id=scheme.id,
        code=scheme.code,
        name=scheme.name,
        description=scheme.description,
        min_amount=scheme.min_amount,
        max_amount=scheme.max_amount,
        annual_interest_rate=scheme.annual_interest_rate,
        interest_method=scheme.interest_method,
        min_tenure_months=scheme.min_tenure_months,
        max_tenure_months=scheme.max_tenure_months,
        repayment_frequency=scheme.repayment_frequency,
        processing_fee_type=scheme.processing_fee_type,
        processing_fee_value=scheme.processing_fee_value,
        guarantor_required=scheme.guarantor_required,
        collateral_required=scheme.collateral_required,
        status=scheme.status,
    )


def _next_scheme_code(db: Session) -> str:
    sequences = []
    for (code,) in db.query(LoanScheme.code).all():
        match = re.fullmatch(r"LN-(\d+)", code)
        if match:
            sequences.append(int(match.group(1)))
    return f"LN-{max(sequences, default=0) + 1:04d}"


def create_loan_scheme(
    db: Session,
    data: LoanSchemeCreate,
    created_by: User,
) -> LoanSchemeOut:
    scheme = LoanScheme(
        code=_next_scheme_code(db),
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
            "Generated loan-scheme code conflicts with another scheme; retry the request",
        ) from exc
    db.refresh(scheme)
    return _to_out(scheme)


def list_loan_schemes(db: Session) -> list[LoanSchemeOut]:
    schemes = db.query(LoanScheme).order_by(LoanScheme.id).all()
    return [_to_out(scheme) for scheme in schemes]


def update_loan_scheme(
    db: Session,
    code: str,
    data: LoanSchemeUpdate,
) -> LoanSchemeOut:
    scheme = (
        db.query(LoanScheme)
        .filter(LoanScheme.code == code)
        .with_for_update()
        .first()
    )
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Loan scheme not found")

    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No loan-scheme fields provided")
    if any(value is None for key, value in changes.items() if key != "description"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Loan-scheme fields cannot be null")

    values = {
        field: getattr(scheme, field)
        for field in LoanSchemeCreate.model_fields
    }
    values.update(changes)
    try:
        validated = LoanSchemeCreate.model_validate(values)
    except ValidationError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=exc.errors(),
        ) from exc

    for field, value in validated.model_dump().items():
        setattr(scheme, field, value)
    db.commit()
    db.refresh(scheme)
    return _to_out(scheme)


def update_loan_scheme_status(
    db: Session,
    code: str,
    data: LoanSchemeStatusUpdate,
) -> LoanSchemeOut:
    scheme = db.query(LoanScheme).filter(LoanScheme.code == code).first()
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Loan scheme not found")
    scheme.status = data.status
    db.commit()
    db.refresh(scheme)
    return _to_out(scheme)


def deactivate_loan_scheme(db: Session, code: str) -> LoanSchemeOut:
    scheme = db.query(LoanScheme).filter(LoanScheme.code == code).first()
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Loan scheme not found")
    scheme.status = "inactive"
    db.commit()
    db.refresh(scheme)
    return _to_out(scheme)
