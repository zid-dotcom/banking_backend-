from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.schemas.employee import DesignationOut
from app.schemas.role import RoleCreate
from app.services import role_service

router = APIRouter()


@router.get(
    "/superadmin/roles",
    response_model=list[DesignationOut],
    tags=["Super Admin Role APIs"],
    summary="List all roles",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_list_roles(
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return role_service.list_roles(db)


@router.post(
    "/superadmin/roles",
    response_model=DesignationOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin Role APIs"],
    summary="Create a role",
    description="**Allowed roles:** SUPER_ADMIN. The code is generated from the name, and the role becomes available in the HR designation list.",
)
def superadmin_create_role(
    data: RoleCreate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return role_service.create_role(db, data)
