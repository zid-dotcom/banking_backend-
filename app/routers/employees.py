from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.employee import (
    DesignationOut,
    EmployeeCreate,
    EmployeeOut,
    EmployeeStatusUpdate,
    EmployeeUpdate,
)
from app.services import employee_service

router = APIRouter()


# ---------------- SUPER ADMIN APIs ----------------

@router.post(
    "/superadmin/employees",
    response_model=EmployeeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin APIs"],
    summary="Add employee record (office-based employee code)",
    description="**Allowed roles:** SUPER_ADMIN. Creates an employee record only; login is created separately.",
)
def superadmin_create_employee(
    data: EmployeeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles()),
):
    return employee_service.create_employee(db, data, created_by=user)


@router.get(
    "/superadmin/employees",
    response_model=list[EmployeeOut],
    tags=["Super Admin APIs"],
    summary="List all employee records",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_list_employees(
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return employee_service.list_employees(db)


@router.post(
    "/superadmin/users/{user_id}/employee-profile",
    response_model=EmployeeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin APIs"],
    summary="Create and link an employee profile for an existing login",
    description="**Allowed roles:** SUPER_ADMIN. Copies the login's name, role, and office. SUPER_ADMIN accounts are excluded. Does not create another login.",
)
def superadmin_create_employee_profile_for_user(
    user_id: int,
    db: Session = Depends(get_db),
    created_by: User = Depends(require_roles()),
):
    return employee_service.create_employee_profile_for_user(
        db,
        user_id=user_id,
        created_by=created_by,
    )


# ---------------- HR HEAD APIs ----------------

@router.get(
    "/hr/designations",
    response_model=list[DesignationOut],
    tags=["HR Head APIs"],
    summary="List designations (roles) for the employee form dropdown",
    description="**Allowed roles:** HR_HEAD, SUPER_ADMIN",
)
def list_designations(
    db: Session = Depends(get_db),
    _=Depends(require_roles("HR_HEAD")),
):
    return employee_service.list_designations(db)


@router.post(
    "/hr/employees",
    response_model=EmployeeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["HR Head APIs"],
    summary="Add employee record (office-based employee code)",
    description="**Allowed roles:** HR_HEAD, SUPER_ADMIN. Requires an active office. The code uses the first three letters of the office name plus a per-office 3-digit sequence. This makes the staff record only; login is created later by IT Admin.",
)
def create_employee(
    data: EmployeeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("HR_HEAD")),
):
    return employee_service.create_employee(db, data, created_by=user)


@router.get(
    "/hr/employees",
    response_model=list[EmployeeOut],
    tags=["HR Head APIs"],
    summary="List all employees",
    description="**Allowed roles:** HR_HEAD, SUPER_ADMIN",
)
def list_employees(
    db: Session = Depends(get_db),
    _=Depends(require_roles("HR_HEAD")),
):
    return employee_service.list_employees(db)


@router.patch(
    "/hr/employees/{employee_code}",
    response_model=EmployeeOut,
    tags=["HR Head APIs"],
    summary="Edit an employee record",
    description="**Allowed roles:** HR_HEAD, SUPER_ADMIN. Updates linked login name, role, and office when those employee fields change. Employee code remains unchanged.",
)
def update_employee(
    employee_code: str,
    data: EmployeeUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles("HR_HEAD")),
):
    return employee_service.update_employee(db, employee_code, data)


@router.patch(
    "/hr/employees/{employee_code}/status",
    response_model=EmployeeOut,
    tags=["HR Head APIs"],
    summary="Activate or deactivate an employee",
    description="**Allowed roles:** HR_HEAD, SUPER_ADMIN. Inactive employees cannot sign in.",
)
def update_employee_status(
    employee_code: str,
    data: EmployeeStatusUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles("HR_HEAD")),
):
    return employee_service.update_employee_status(db, employee_code, data.status)


@router.delete(
    "/hr/employees/{employee_code}",
    response_model=EmployeeOut,
    tags=["HR Head APIs"],
    summary="Soft-delete an employee",
    description="**Allowed roles:** HR_HEAD, SUPER_ADMIN. Sets the employee inactive; the employee record is retained and login is blocked.",
)
def delete_employee(
    employee_code: str,
    db: Session = Depends(get_db),
    _=Depends(require_roles("HR_HEAD")),
):
    return employee_service.update_employee_status(db, employee_code, "inactive")