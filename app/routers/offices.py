from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.schemas.office import (
    OfficeCreate,
    OfficeNameUpdate,
    OfficeOut,
    OfficeStatusUpdate,
)
from app.services import office_service

router = APIRouter()


@router.get(
    "/hr/offices",
    response_model=list[OfficeOut],
    tags=["HR Head APIs"],
    summary="List active offices for employee assignment",
    description="**Allowed roles:** HR_HEAD, SUPER_ADMIN",
)
def hr_list_offices(
    db: Session = Depends(get_db),
    _=Depends(require_roles("HR_HEAD")),
):
    return office_service.list_active_offices(db)


@router.post(
    "/superadmin/offices",
    response_model=OfficeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin APIs"],
    summary="Create an office",
    description="**Allowed roles:** SUPER_ADMIN. Create hierarchy in order: central, state, district, branch.",
)
def superadmin_create_office(
    data: OfficeCreate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return office_service.create_office(db, data)


@router.get(
    "/superadmin/offices",
    response_model=list[OfficeOut],
    tags=["Super Admin APIs"],
    summary="List all offices",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_list_offices(
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return office_service.list_offices(db)


@router.patch(
    "/superadmin/offices/{office_code}",
    response_model=OfficeOut,
    tags=["Super Admin APIs"],
    summary="Correct an office name",
    description="**Allowed roles:** SUPER_ADMIN. Office code and hierarchy are unchanged.",
)
def superadmin_update_office(
    office_code: str,
    data: OfficeNameUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return office_service.update_office_name(db, office_code, data)


@router.patch(
    "/superadmin/offices/{office_code}/status",
    response_model=OfficeOut,
    tags=["Super Admin APIs"],
    summary="Activate or deactivate an office",
    description="**Allowed roles:** SUPER_ADMIN. Inactive offices and their descendants cannot be used for employee login.",
)
def superadmin_update_office_status(
    office_code: str,
    data: OfficeStatusUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return office_service.update_office_status(db, office_code, data.status)


@router.delete(
    "/superadmin/offices/{office_code}",
    response_model=OfficeOut,
    tags=["Super Admin APIs"],
    summary="Soft-delete an office",
    description="**Allowed roles:** SUPER_ADMIN. Sets the office inactive; the office record is retained.",
)
def superadmin_delete_office(
    office_code: str,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return office_service.update_office_status(db, office_code, "inactive")