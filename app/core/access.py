from sqlalchemy.orm import Session

from app.models.employee import Employee
from app.models.office import Office
from app.models.user import User


def is_office_active(db: Session, office_id: int | None) -> bool:
    if office_id is None:
        return False

    office = db.get(Office, office_id)
    visited = set()
    while office is not None:
        if office.id in visited or office.status != "active":
            return False
        visited.add(office.id)
        if office.parent_id is None:
            return True
        office = db.get(Office, office.parent_id)
    return False


def user_can_access(db: Session, user: User) -> bool:
    if not user.is_active or not is_office_active(db, user.office_id):
        return False

    if user.employee_id is not None:
        employee = db.get(Employee, user.employee_id)
        if (
            employee is None
            or employee.status != "active"
            or not is_office_active(db, employee.office_id)
        ):
            return False
    return True
