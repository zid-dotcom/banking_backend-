from fastapi import APIRouter, Depends, Query, status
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


# ---------------- SUPER ADMIN EMPLOYEE APIs ----------------

@router.post(
    "/superadmin/employees",
    response_model=EmployeeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Super Admin Employee APIs"],
    summary="Create employee and login",
    description="**Allowed roles:** SUPER_ADMIN. Creates both records in one request. The generated employee code is also the login username; provide the initial password.",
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
    tags=["Super Admin Employee APIs"],
    summary="List employees, optionally by office",
    description="**Allowed roles:** SUPER_ADMIN. Filter by office_code to list employees assigned to one office.",
)
def superadmin_list_employees(
    office_code: str | None = Query(default=None, max_length=30),
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return employee_service.list_employees(db, office_code=office_code)


@router.patch(
    "/superadmin/employees/{employee_code}",
    response_model=EmployeeOut,
    tags=["Super Admin Employee APIs"],
    summary="Edit an employee",
    description="**Allowed roles:** SUPER_ADMIN. Employee code remains unchanged.",
)
def superadmin_update_employee(
    employee_code: str,
    data: EmployeeUpdate,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return employee_service.update_employee(db, employee_code, data)


@router.delete(
    "/superadmin/employees/{employee_code}",
    response_model=EmployeeOut,
    tags=["Super Admin Employee APIs"],
    summary="Deactivate an employee",
    description="**Allowed roles:** SUPER_ADMIN. Soft-deactivates the employee and blocks login; the record is retained.",
)
def superadmin_delete_employee(
    employee_code: str,
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return employee_service.update_employee_status(db, employee_code, "inactive")


# ---------------- HR HEAD APIs ----------------

@router.get(
    "/hr/designations",
    response_model=list[DesignationOut],
    tags=["HR Head Employee APIs"],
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
    tags=["HR Head Employee APIs"],
    summary="Create employee and login",
    description="**Allowed roles:** HR_HEAD, SUPER_ADMIN. Requires an active office. Creates the employee and login together; employee code is the login username. Aadhaar is validated but only its last four digits are stored.",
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
    tags=["HR Head Employee APIs"],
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
    tags=["HR Head Employee APIs"],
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
    tags=["HR Head Employee APIs"],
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
    tags=["HR Head Employee APIs"],
    summary="Soft-delete an employee",
    description="**Allowed roles:** HR_HEAD, SUPER_ADMIN. Sets the employee inactive; the employee record is retained and login is blocked.",
)
def delete_employee(
    employee_code: str,
    db: Session = Depends(get_db),
    _=Depends(require_roles("HR_HEAD")),
):
    return employee_service.update_employee_status(db, employee_code, "inactive")