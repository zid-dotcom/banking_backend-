from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.employee import Employee
from app.models.office import Office
from app.models.user import User
from app.schemas.dashboard import CentralDashboardOut


def get_central_dashboard(db: Session) -> CentralDashboardOut:
    office_groups = (
        db.query(Office.office_type, Office.status, func.count(Office.id))
        .group_by(Office.office_type, Office.status)
        .all()
    )
    offices_by_type: dict[str, int] = {}
    offices_by_status: dict[str, int] = {}
    for office_type, office_status, count in office_groups:
        offices_by_type[office_type] = offices_by_type.get(office_type, 0) + count
        offices_by_status[office_status] = offices_by_status.get(office_status, 0) + count

    employee_groups = (
        db.query(Employee.status, func.count(Employee.id))
        .group_by(Employee.status)
        .all()
    )
    employees_by_status = {employee_status: count for employee_status, count in employee_groups}

    user_groups = (
        db.query(User.is_active, func.count(User.id))
        .group_by(User.is_active)
        .all()
    )
    users_by_status = {is_active: count for is_active, count in user_groups}

    return CentralDashboardOut(
        central_offices=offices_by_type.get("central", 0),
        states=offices_by_type.get("state", 0),
        districts=offices_by_type.get("district", 0),
        branches=offices_by_type.get("branch", 0),
        shops=offices_by_type.get("shop", 0),
        warehouses=offices_by_type.get("warehouse", 0),
        collection_centres=offices_by_type.get("collection_centre", 0),
        active_offices=offices_by_status.get("active", 0),
        inactive_offices=offices_by_status.get("inactive", 0),
        total_employees=sum(employees_by_status.values()),
        active_employees=employees_by_status.get("active", 0),
        inactive_employees=employees_by_status.get("inactive", 0),
        total_users=sum(users_by_status.values()),
        active_users=users_by_status.get(True, 0),
        inactive_users=users_by_status.get(False, 0),
    )
