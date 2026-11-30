from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.core.employee_codes import office_employee_prefix
from app.models.office import Office
from app.schemas.office import OfficeCreate, OfficeNameUpdate, OfficeOut


def _to_out(db: Session, office: Office) -> OfficeOut:
    parent = db.get(Office, office.parent_id) if office.parent_id else None
    state = db.get(Office, office.state_id) if office.state_id else None
    district = db.get(Office, office.district_id) if office.district_id else None
    return OfficeOut(
        id=office.id,
        code=office.code,
        name=office.name,
        office_type=office.office_type,
        parent_code=parent.code if parent else None,
        state_code=state.code if state else None,
        district_code=district.code if district else None,
        cost_centre=office.cost_centre,
        status=office.status,
    )


def create_office(db: Session, data: OfficeCreate) -> OfficeOut:
    if db.query(Office).filter(Office.code == data.code).first():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Office code already exists")

    parent = None
    if data.parent_code:
        parent = db.query(Office).filter(Office.code == data.parent_code).first()
        if not parent:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Parent office {data.parent_code} not found")
        if not is_office_active(db, parent.id):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Parent office is not active")

    expected_parent_type = {
        "state": "central",
        "district": "state",
        "branch": "district",
    }.get(data.office_type)
    if data.office_type == "central":
        if parent:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Central office cannot have a parent")
        if db.query(Office).filter(Office.office_type == "central").first():
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "A central office already exists")
    elif expected_parent_type and not parent:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{data.office_type.title()} office requires a {expected_parent_type} parent")
    elif expected_parent_type and parent.office_type != expected_parent_type:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            f"{data.office_type.title()} office must be created under a {expected_parent_type} office",
        )

    state_id = None
    district_id = None
    if parent:
        state_id = parent.id if parent.office_type == "state" else parent.state_id
        district_id = parent.id if parent.office_type == "district" else parent.district_id

    office = Office(
        code=data.code,
        name=data.name,
        office_type=data.office_type,
        parent_id=parent.id if parent else None,
        state_id=state_id,
        district_id=district_id,
        cost_centre=data.cost_centre,
    )
    db.add(office)
    db.flush()

    if office.office_type == "state":
        office.state_id = office.id
    elif office.office_type == "district":
        office.district_id = office.id

    db.commit()
    db.refresh(office)
    return _to_out(db, office)


def list_offices(db: Session) -> list[OfficeOut]:
    offices = db.query(Office).order_by(Office.id).all()
    return [_to_out(db, office) for office in offices]


def list_active_offices(db: Session) -> list[OfficeOut]:
    offices = db.query(Office).order_by(Office.id).all()
    offices = [office for office in offices if is_office_active(db, office.id)]
    return [_to_out(db, office) for office in offices]


def update_office_name(db: Session, code: str, data: OfficeNameUpdate) -> OfficeOut:
    office = db.query(Office).filter(Office.code == code).first()
    if not office:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Office not found")

    prefix = office_employee_prefix(data.name)
    if len(prefix) != 3:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Office name must contain at least three letters for employee codes",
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
            f"Office prefix {prefix} conflicts with office {conflicting_office.code}",
        )

    office.name = data.name
    db.commit()
    db.refresh(office)
    return _to_out(db, office)


def update_office_status(db: Session, code: str, new_status: str) -> OfficeOut:
    office = db.query(Office).filter(Office.code == code).first()
    if not office:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Office not found")

    if new_status == "active" and office.parent_id and not is_office_active(db, office.parent_id):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Cannot activate an office while its parent office is inactive",
        )

    office.status = new_status
    db.commit()
    db.refresh(office)
    return _to_out(db, office)