from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.savings_scheme import (
    SavingsSchemeCreate,
    SavingsSchemeOut,
    SavingsSchemeStatusUpdate,
    SavingsSchemeUpdate,
)
from app.services import savings_scheme_service

router = APIRouter()


@router.post(
    "/superadmin/savings-schemes",
    response_model=SavingsSchemeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin Savings Scheme APIs"],
    summary="Create a savings scheme",
    description="**Allowed roles:** SUPER_ADMIN. New schemes start inactive.",
)
def superadmin_create_savings_scheme(
    data: SavingsSchemeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles()),
):
    return savings_scheme_service.create_savings_scheme(db, data, created_by=user)


@router.get(
    "/superadmin/savings-schemes",
    response_model=list[SavingsSchemeOut],
    tags=["Super Admin Savings Scheme APIs"],
    summary="List savings schemes",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_list_savings_schemes(
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return savings_scheme_service.list_savings_schemes(db)


@router.get(
    "/superadmin/savings-schemes/{scheme_code}",
    response_model=SavingsSchemeOut,
    tags=["Super Admin Savings Scheme APIs"],
    summary="Get a savings scheme",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_get_savings_scheme(
    scheme_code: str,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return savings_scheme_service.get_savings_scheme(db, scheme_code)


@router.patch(
    "/superadmin/savings-schemes/{scheme_code}",
    response_model=SavingsSchemeOut,
    tags=["Super Admin Savings Scheme APIs"],
    summary="Edit a savings scheme",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_update_savings_scheme(
    scheme_code: str,
    data: SavingsSchemeUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return savings_scheme_service.update_savings_scheme(db, scheme_code, data)


@router.patch(
    "/superadmin/savings-schemes/{scheme_code}/status",
    response_model=SavingsSchemeOut,
    tags=["Super Admin Savings Scheme APIs"],
    summary="Activate or deactivate a savings scheme",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_update_savings_scheme_status(
    scheme_code: str,
    data: SavingsSchemeStatusUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return savings_scheme_service.update_savings_scheme_status(db, scheme_code, data)


@router.delete(
    "/superadmin/savings-schemes/{scheme_code}",
    response_model=SavingsSchemeOut,
    tags=["Super Admin Savings Scheme APIs"],
    summary="Deactivate a savings scheme",
    description="**Allowed roles:** SUPER_ADMIN. Soft-deactivates the scheme and retains its record.",
)
def superadmin_delete_savings_scheme(
    scheme_code: str,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return savings_scheme_service.deactivate_savings_scheme(db, scheme_code)
