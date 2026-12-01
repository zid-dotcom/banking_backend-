from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.investment_scheme import (
    InvestmentSchemeCreate,
    InvestmentSchemeOut,
    InvestmentSchemeStatusUpdate,
    InvestmentSchemeUpdate,
)
from app.services import investment_scheme_service

router = APIRouter()


@router.post(
    "/superadmin/investment-schemes",
    response_model=InvestmentSchemeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin Investment Scheme APIs"],
    summary="Create an investment scheme",
    description="**Allowed roles:** SUPER_ADMIN. Sets fixed daily, weekly, and monthly amounts. New schemes start inactive.",
)
def superadmin_create_investment_scheme(
    data: InvestmentSchemeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles()),
):
    return investment_scheme_service.create_investment_scheme(db, data, created_by=user)


@router.get(
    "/superadmin/investment-schemes",
    response_model=list[InvestmentSchemeOut],
    tags=["Super Admin Investment Scheme APIs"],
    summary="List investment schemes",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_list_investment_schemes(
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return investment_scheme_service.list_investment_schemes(db)


@router.patch(
    "/superadmin/investment-schemes/{scheme_code}",
    response_model=InvestmentSchemeOut,
    tags=["Super Admin Investment Scheme APIs"],
    summary="Edit an investment scheme",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_update_investment_scheme(
    scheme_code: str,
    data: InvestmentSchemeUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return investment_scheme_service.update_investment_scheme(db, scheme_code, data)


@router.patch(
    "/superadmin/investment-schemes/{scheme_code}/status",
    response_model=InvestmentSchemeOut,
    tags=["Super Admin Investment Scheme APIs"],
    summary="Activate or deactivate an investment scheme",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_update_investment_scheme_status(
    scheme_code: str,
    data: InvestmentSchemeStatusUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return investment_scheme_service.update_investment_scheme_status(db, scheme_code, data)


@router.delete(
    "/superadmin/investment-schemes/{scheme_code}",
    response_model=InvestmentSchemeOut,
    tags=["Super Admin Investment Scheme APIs"],
    summary="Deactivate an investment scheme",
    description="**Allowed roles:** SUPER_ADMIN. Soft-deactivates the scheme and retains its record.",
)
def superadmin_delete_investment_scheme(
    scheme_code: str,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return investment_scheme_service.deactivate_investment_scheme(db, scheme_code)
