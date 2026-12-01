from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.deposit_scheme import (
    DepositSchemeCreate,
    DepositSchemeOut,
    DepositSchemeStatusUpdate,
    DepositSchemeUpdate,
)
from app.services import deposit_scheme_service

router = APIRouter()


@router.post(
    "/superadmin/deposit-schemes",
    response_model=DepositSchemeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin Deposit Scheme APIs"],
    summary="Create a fixed-deposit scheme",
    description="**Allowed roles:** SUPER_ADMIN. Configures a one-time deposit range and term. New schemes start inactive.",
)
def superadmin_create_deposit_scheme(
    data: DepositSchemeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles()),
):
    return deposit_scheme_service.create_deposit_scheme(db, data, created_by=user)


@router.get(
    "/superadmin/deposit-schemes",
    response_model=list[DepositSchemeOut],
    tags=["Super Admin Deposit Scheme APIs"],
    summary="List fixed-deposit schemes",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_list_deposit_schemes(
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return deposit_scheme_service.list_deposit_schemes(db)


@router.patch(
    "/superadmin/deposit-schemes/{scheme_code}",
    response_model=DepositSchemeOut,
    tags=["Super Admin Deposit Scheme APIs"],
    summary="Edit a fixed-deposit scheme",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_update_deposit_scheme(
    scheme_code: str,
    data: DepositSchemeUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return deposit_scheme_service.update_deposit_scheme(db, scheme_code, data)


@router.patch(
    "/superadmin/deposit-schemes/{scheme_code}/status",
    response_model=DepositSchemeOut,
    tags=["Super Admin Deposit Scheme APIs"],
    summary="Activate or deactivate a fixed-deposit scheme",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_update_deposit_scheme_status(
    scheme_code: str,
    data: DepositSchemeStatusUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return deposit_scheme_service.update_deposit_scheme_status(db, scheme_code, data)


@router.delete(
    "/superadmin/deposit-schemes/{scheme_code}",
    response_model=DepositSchemeOut,
    tags=["Super Admin Deposit Scheme APIs"],
    summary="Deactivate a fixed-deposit scheme",
    description="**Allowed roles:** SUPER_ADMIN. Soft-deactivates the scheme and retains its record.",
)
def superadmin_delete_deposit_scheme(
    scheme_code: str,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return deposit_scheme_service.deactivate_deposit_scheme(db, scheme_code)
