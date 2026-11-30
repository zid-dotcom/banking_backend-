from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.access import is_office_active
from app.core.security import hash_password
from app.models.employee import Employee
from app.models.office import Office
from app.models.role import Role
from app.models.user import User
from app.schemas.employee import EmployeeOut
from app.schemas.user import LoginFromEmployee, UserCreate, UserOut
from app.services.employee_service import _to_out as employee_to_out


def _to_out(db: Session, user: User) -> UserOut:
    role = db.get(Role, user.role_id)
    office = db.get(Office, user.office_id)
    employee = db.get(Employee, user.employee_id) if user.employee_id is not None else None
    return UserOut(
        id=user.id,
        username=user.username,
        full_name=user.full_name,
        role_code=role.code,
        office_code=office.code,
        is_active=user.is_active,
        employee_code=employee.employee_code if employee else None,
    )


def create_user(db: Session, data: UserCreate, blocked_roles: tuple = ("SUPER_ADMIN",)) -> UserOut:
    if data.role_code in blocked_roles:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Role {data.role_code} cannot be created from this endpoint",
        )

    if db.query(User).filter(User.username == data.username).first():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Username already exists")

    role = db.query(Role).filter(Role.code == data.role_code).first()
    if not role:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Role {data.role_code} not found")

    office = db.query(Office).filter(Office.code == data.office_code).first()
    if not office:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Office {data.office_code} not found")
    if not is_office_active(db, office.id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Office is not active")

    user = User(
        username=data.username,
        password_hash=hash_password(data.password),
        full_name=data.full_name,
        role_id=role.id,
        office_id=office.id,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _to_out(db, user)


def list_users(db: Session) -> list[UserOut]:
    return [_to_out(db, u) for u in db.query(User).order_by(User.id).all()]


def create_user_from_employee(
    db: Session,
    data: LoginFromEmployee,
    blocked_roles: tuple = ("SUPER_ADMIN", "IT_ADMIN"),
) -> UserOut:
    employee = (
        db.query(Employee)
        .filter(Employee.employee_code == data.employee_code)
        .with_for_update()
        .first()
    )
    if not employee:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    if employee.status != "active":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Employee is not active")
    if employee.office_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Employee has no office yet")
    if db.query(User).filter(User.employee_id == employee.id).first():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Employee already has a login")
    if db.query(User).filter(User.username == data.username).first():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Username already exists")

    role = db.get(Role, employee.designation_role_id)
    if not role:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee designation not found")
    if role.code in blocked_roles:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Role {role.code} cannot be created from this endpoint",
        )

    office = db.get(Office, employee.office_id)
    if not office:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee office not found")
    if not is_office_active(db, office.id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Office is not active")

    user = User(
        username=data.username,
        password_hash=hash_password(data.password),
        full_name=employee.full_name,
        role_id=role.id,
        office_id=office.id,
        employee_id=employee.id,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Employee already has a login or the username is already in use",
        ) from exc
    db.refresh(user)
    return _to_out(db, user)


def list_employees_pending_login(db: Session) -> list[EmployeeOut]:
    employees = (
        db.query(Employee)
        .join(Office, Employee.office_id == Office.id)
        .outerjoin(User, User.employee_id == Employee.id)
        .filter(
            Employee.status == "active",
            Office.status == "active",
            User.id.is_(None),
        )
        .order_by(Employee.id)
        .all()
    )
    return [
        employee_to_out(db, employee)
        for employee in employees
        if is_office_active(db, employee.office_id)
    ]