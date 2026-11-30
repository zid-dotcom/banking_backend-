from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import require_roles
from app.schemas.employee import EmployeeOut
from app.schemas.user import LoginFromEmployee, UserCreate, UserOut
from app.services import user_service

router = APIRouter()


# ---------------- SUPER ADMIN APIs ----------------

@router.post(
    "/superadmin/users",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin APIs"],
    summary="Create user login (any role except SUPER_ADMIN)",
    description="**Allowed roles:** SUPER_ADMIN only",
)
def superadmin_create_user(
    data: UserCreate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return user_service.create_user(db, data, blocked_roles=("SUPER_ADMIN",))


@router.get(
    "/superadmin/users",
    response_model=list[UserOut],
    tags=["Super Admin APIs"],
    summary="List all user logins",
    description="**Allowed roles:** SUPER_ADMIN only",
)
def superadmin_list_users(
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return user_service.list_users(db)


# ---------------- IT ADMIN APIs ----------------

@router.get(
    "/itadmin/employees/pending-login",
    response_model=list[EmployeeOut],
    tags=["IT Admin APIs"],
    summary="List active employees who do not have a login",
    description="**Allowed roles:** IT_ADMIN, SUPER_ADMIN",
)
def itadmin_pending_login(
    db: Session = Depends(get_db),
    _=Depends(require_roles("IT_ADMIN")),
):
    return user_service.list_employees_pending_login(db)


@router.post(
    "/itadmin/users/from-employee",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    tags=["IT Admin APIs"],
    summary="Create a login from an employee record",
    description="**Allowed roles:** IT_ADMIN, SUPER_ADMIN. Name, role, and office are copied from the employee. SUPER_ADMIN and IT_ADMIN designations are blocked.",
)
def itadmin_create_login_from_employee(
    data: LoginFromEmployee,
    db: Session = Depends(get_db),
    _=Depends(require_roles("IT_ADMIN")),
):
    return user_service.create_user_from_employee(
        db,
        data,
        blocked_roles=("SUPER_ADMIN", "IT_ADMIN"),
    )


@router.post(
    "/itadmin/users",
    response_model=UserOut,
    status_code=status.HTTP_201_CREATED,
    tags=["IT Admin APIs"],
    summary="Create user login (not IT_ADMIN, not SUPER_ADMIN)",
    description="**Allowed roles:** IT_ADMIN, SUPER_ADMIN",
)
def itadmin_create_user(
    data: UserCreate,
    db: Session = Depends(get_db),
    _=Depends(require_roles("IT_ADMIN")),
):
    return user_service.create_user(db, data, blocked_roles=("SUPER_ADMIN", "IT_ADMIN"))


@router.get(
    "/itadmin/users",
    response_model=list[UserOut],
    tags=["IT Admin APIs"],
    summary="List all user logins",
    description="**Allowed roles:** IT_ADMIN, SUPER_ADMIN",
)
def itadmin_list_users(
    db: Session = Depends(get_db),
    _=Depends(require_roles("IT_ADMIN")),
):
    return user_service.list_users(db)