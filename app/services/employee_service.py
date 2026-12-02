from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.access import is_office_active
from app.core.employee_codes import office_employee_prefix
from app.core.security import hash_password
from app.models.employee import Employee
from app.models.office import Office
from app.models.role import Role
from app.models.user import User
from app.schemas.employee import (
    DesignationOut,
    EmployeeCreate,
    EmployeeCreatorOut,
    EmployeeOut,
    EmployeeUpdate,
)


def list_designations(db: Session) -> list[DesignationOut]:
    roles = db.query(Role).filter(Role.code != "SUPER_ADMIN").order_by(Role.id).all()
    return [DesignationOut(id=r.id, code=r.code, name=r.name) for r in roles]


def _to_out(db: Session, emp: Employee) -> EmployeeOut:
    role = db.get(Role, emp.designation_role_id)
    office = db.get(Office, emp.office_id) if emp.office_id else None
    creator = db.get(User, emp.created_by)
    employee_user = (
        db.query(User)
        .filter(User.employee_id == emp.id)
        .first()
    )
    if not creator:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Employee creator record not found")
    creator_role = db.get(Role, creator.role_id)
    if not creator_role:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Employee creator role not found")

    return EmployeeOut(
        id=emp.id,
        employee_code=emp.employee_code,
        full_name=emp.full_name,
        role_code=role.code,
        role_name=role.name,
        office_code=office.code if office else None,
        created_by=EmployeeCreatorOut(
            full_name=creator.full_name,
            username=creator.username,
            role_code=creator_role.code,
            role_name=creator_role.name,
        ),
        referral_code=employee_user.referral_code if employee_user else None,
        phone=emp.phone,
        email=emp.email,
        address=emp.address,
        aadhaar_last4=emp.aadhaar_last4,
        joining_date=emp.joining_date,
        status=emp.status,
    )


def create_employee(
    db: Session,
    data: EmployeeCreate,
    created_by: User,
) -> EmployeeOut:
    if data.role_code == "SUPER_ADMIN":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Cannot hire this designation")

    role = db.query(Role).filter(Role.code == data.role_code).first()
    if not role:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Designation {data.role_code} not found")

    office = (
        db.query(Office)
        .filter(Office.code == data.office_code)
        .with_for_update()
        .first()
    )
    if not office:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Office {data.office_code} not found")
    if not is_office_active(db, office.id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Office is not active")

    prefix = office_employee_prefix(office.name)
    if len(prefix) != 3:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Office name must contain at least three letters to generate an employee code",
        )

    conflicting_office = next(
        (
            other
            for other in db.query(Office).filter(Office.id != office.id).all()
            if office_employee_prefix(other.name) == prefix
        ),
        None,
    )
    if conflicting_office:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Office prefix {prefix} conflicts with office {conflicting_office.code}; office names must have unique first-three-letter prefixes",
        )

    existing_codes = (
        db.query(Employee.employee_code)
        .filter(Employee.office_id == office.id)
        .all()
    )
    sequences = [
        int(code[3:])
        for (code,) in existing_codes
        if len(code) == 6 and code[:3] == prefix and code[3:].isdigit()
    ]
    next_sequence = max(sequences, default=0) + 1
    if next_sequence > 999:
        raise HTTPException(status.HTTP_409_CONFLICT, "Office has reached its 999 employee-code limit")
    employee_code = f"{prefix}{next_sequence:03d}"

    emp = Employee(
        employee_code=employee_code,
        full_name=data.full_name,
        designation_role_id=role.id,
        office_id=office.id,
        phone=data.phone,
        email=data.email,
        address=data.address,
        aadhaar_last4=data.aadhaar_number[-4:] if data.aadhaar_number else None,
        created_by=created_by.id,
    )
    if data.joining_date:
        emp.joining_date = data.joining_date

    db.add(emp)
    try:
        db.flush()
        db.add(
            User(
                username=employee_code,
                password_hash=hash_password(data.password),
                full_name=emp.full_name,
                role_id=role.id,
                office_id=office.id,
                employee_id=emp.id,
            )
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Employee code or generated login username conflicts with an existing record",
        ) from exc
    db.refresh(emp)
    return _to_out(db, emp)


def list_employees(
    db: Session,
    office_code: str | None = None,
) -> list[EmployeeOut]:
    query = db.query(Employee)
    if office_code:
        office = db.query(Office).filter(Office.code == office_code).first()
        if not office:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Office {office_code} not found")
        query = query.filter(Employee.office_id == office.id)
    return [_to_out(db, employee) for employee in query.order_by(Employee.id).all()]


def update_employee(db: Session, code: str, data: EmployeeUpdate) -> EmployeeOut:
    employee = (
        db.query(Employee)
        .filter(Employee.employee_code == code)
        .with_for_update()
        .first()
    )
    if not employee:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")

    changes = data.model_dump(exclude_unset=True)
    if not changes:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No employee fields provided")

    if "full_name" in changes:
        if changes["full_name"] is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Employee name cannot be empty")
        employee.full_name = changes["full_name"]

    if "role_code" in changes:
        role_code = changes["role_code"]
        if role_code is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Employee role cannot be empty")
        if role_code == "SUPER_ADMIN":
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Cannot assign SUPER_ADMIN designation")
        role = db.query(Role).filter(Role.code == role_code).first()
        if not role:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Designation {role_code} not found")
        if role.code == "IT_ADMIN" and db.query(User).filter(User.employee_id == employee.id).first():
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Cannot assign IT_ADMIN to an employee with a linked login",
            )
        employee.designation_role_id = role.id

    if "office_code" in changes:
        office_code = changes["office_code"]
        if office_code is None:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Employee office cannot be empty")
        office = db.query(Office).filter(Office.code == office_code).first()
        if not office:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Office {office_code} not found")
        if not is_office_active(db, office.id):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Office is not active")
        employee.office_id = office.id

    for field in ("phone", "email", "address", "joining_date"):
        if field in changes:
            setattr(employee, field, changes[field])

    if "aadhaar_number" in changes:
        aadhaar_number = changes["aadhaar_number"]
        employee.aadhaar_last4 = aadhaar_number[-4:] if aadhaar_number else None

    linked_user = db.query(User).filter(User.employee_id == employee.id).first()
    if linked_user:
        linked_user.full_name = employee.full_name
        linked_user.role_id = employee.designation_role_id
        linked_user.office_id = employee.office_id

    db.commit()
    db.refresh(employee)
    return _to_out(db, employee)


def update_employee_status(db: Session, code: str, new_status: str) -> EmployeeOut:
    employee = (
        db.query(Employee)
        .filter(Employee.employee_code == code)
        .with_for_update()
        .first()
    )
    if not employee:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Employee not found")
    if new_status == "active" and not is_office_active(db, employee.office_id):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Cannot activate an employee without an active office",
        )

    employee.status = new_status
    db.commit()
    db.refresh(employee)
    return _to_out(db, employee)