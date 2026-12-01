from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.schemas.loan_scheme import (
    LoanSchemeCreate,
    LoanSchemeOut,
    LoanSchemeStatusUpdate,
    LoanSchemeUpdate,
)
from app.services import loan_scheme_service

router = APIRouter()


@router.post(
    "/superadmin/loan-schemes",
    response_model=LoanSchemeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin Loan Scheme APIs"],
    summary="Create a loan scheme",
    description="**Allowed roles:** SUPER_ADMIN. Scheme code is generated automatically. New schemes start inactive.",
)
def superadmin_create_loan_scheme(
    data: LoanSchemeCreate,
    db: Session = Depends(get_db),
    user=Depends(require_roles()),
):
    return loan_scheme_service.create_loan_scheme(db, data, created_by=user)


@router.get(
    "/superadmin/loan-schemes",
    response_model=list[LoanSchemeOut],
    tags=["Super Admin Loan Scheme APIs"],
    summary="List loan schemes",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_list_loan_schemes(
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return loan_scheme_service.list_loan_schemes(db)


@router.patch(
    "/superadmin/loan-schemes/{scheme_code}",
    response_model=LoanSchemeOut,
    tags=["Super Admin Loan Scheme APIs"],
    summary="Edit a loan scheme",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_update_loan_scheme(
    scheme_code: str,
    data: LoanSchemeUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return loan_scheme_service.update_loan_scheme(db, scheme_code, data)


@router.patch(
    "/superadmin/loan-schemes/{scheme_code}/status",
    response_model=LoanSchemeOut,
    tags=["Super Admin Loan Scheme APIs"],
    summary="Activate or deactivate a loan scheme",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_update_loan_scheme_status(
    scheme_code: str,
    data: LoanSchemeStatusUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return loan_scheme_service.update_loan_scheme_status(db, scheme_code, data)


@router.delete(
    "/superadmin/loan-schemes/{scheme_code}",
    response_model=LoanSchemeOut,
    tags=["Super Admin Loan Scheme APIs"],
    summary="Deactivate a loan scheme",
    description="**Allowed roles:** SUPER_ADMIN. Soft-deactivates the scheme and retains its record.",
)
def superadmin_delete_loan_scheme(
    scheme_code: str,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return loan_scheme_service.deactivate_loan_scheme(db, scheme_code)
