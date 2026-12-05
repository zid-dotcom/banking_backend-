from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.core.employee_codes import office_employee_prefix, office_member_code_prefix
from app.models.cost_centre import CostCentre
from app.models.office import Office
from app.models.user import User
from app.schemas.member_registration import (
    RegistrationOfficeOption,
    RegistrationOfficeOptionsOut,
)
from app.schemas.office import OfficeCreate, OfficeNameUpdate, OfficeOut
from app.services.cost_centre_service import to_summary as cost_centre_to_summary
from app.services.savings_cash_workflow_service import _district_for_staff


def _to_out(db: Session, office: Office) -> OfficeOut:
    parent = db.get(Office, office.parent_id) if office.parent_id else None
    state = db.get(Office, office.state_id) if office.state_id else None
    district = db.get(Office, office.district_id) if office.district_id else None
    cost_centre = (
        db.query(CostCentre)
        .filter(CostCentre.branch_office_id == office.id)
        .first()
        if office.office_type == "branch"
        else None
    )
    return OfficeOut(
        id=office.id,
        code=office.code,
        account_number_code=office.account_number_code,
        name=office.name,
        office_type=office.office_type,
        parent_code=parent.code if parent else None,
        state_code=state.code if state else None,
        state_name=state.name if state else None,
        district_code=district.code if district else None,
        district_name=district.name if district else None,
        cost_centre_code=cost_centre.code if cost_centre else None,
        cost_centre_name=cost_centre.name if cost_centre else None,
        cost_centre=cost_centre_to_summary(db, cost_centre) if cost_centre else None,
        status=office.status,
    )


def create_office(db: Session, data: OfficeCreate) -> OfficeOut:
    prefix = office_employee_prefix(data.name)
    if len(prefix) != 3:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Office name must contain at least three letters to generate its code",
        )
    conflicting_office = next(
        (
            other
            for other in db.query(Office).all()
            if office_employee_prefix(other.name) == prefix
        ),
        None,
    )
    if conflicting_office:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Office name prefix {prefix} conflicts with office {conflicting_office.code}; choose a different name",
        )
    if data.office_type == "branch":
        member_prefix = office_member_code_prefix(data.name)
        conflicting_branch = next(
            (
                other
                for other in db.query(Office).filter(Office.office_type == "branch").all()
                if office_member_code_prefix(other.name) == member_prefix
            ),
            None,
        )
        if conflicting_branch:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Branch name prefix {member_prefix} conflicts with branch {conflicting_branch.code}; branch names must have unique first two letters",
            )

    parent = None
    if data.parent_code:
        parent = db.query(Office).filter(Office.code == data.parent_code).first()
        if not parent:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Parent office {data.parent_code} not found")
        if not is_office_active(db, parent.id):
            raise HTTPException(status.HTTP_400_BAD_REQUEST, "Parent office is not active")

    existing_codes = (
        db.query(Office.code)
        .filter(Office.code.like(f"{prefix}%"))
        .all()
    )
    sequences = [
        int(code[3:])
        for (code,) in existing_codes
        if len(code) == 6 and code[:3] == prefix and code[3:].isdigit()
    ]
    next_sequence = max(sequences, default=0) + 1
    if next_sequence > 999:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Office code sequence for prefix {prefix} is full",
        )
    office_code = f"{prefix}{next_sequence:03d}"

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

    account_number_code = None
    if data.office_type == "district":
        central_office = (
            db.query(Office)
            .filter(Office.office_type == "central")
            .with_for_update()
            .first()
        )
        if not central_office:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "A central office is required to allocate district account codes",
            )
        last_account_code = (
            db.query(func.max(Office.account_number_code))
            .filter(Office.office_type == "district")
            .scalar()
        )
    elif data.office_type == "branch":
        district = (
            db.query(Office)
            .filter(Office.id == parent.id)
            .with_for_update()
            .first()
        )
        if not district:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "District office is required to allocate branch account codes",
            )
        last_account_code = (
            db.query(func.max(Office.account_number_code))
            .filter(
                Office.office_type == "branch",
                Office.district_id == district.id,
            )
            .scalar()
        )
    else:
        last_account_code = None

    if data.office_type in {"district", "branch"}:
        next_account_code = int(last_account_code or 0) + 1
        if next_account_code > 999:
            scope = "district" if data.office_type == "district" else "district's branch"
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"The {scope} account code sequence is full",
            )
        account_number_code = f"{next_account_code:03d}"

    state_id = None
    district_id = None
    if parent:
        state_id = parent.id if parent.office_type == "state" else parent.state_id
        district_id = parent.id if parent.office_type == "district" else parent.district_id

    office = Office(
        code=office_code,
        account_number_code=account_number_code,
        name=data.name,
        office_type=data.office_type,
        parent_id=parent.id if parent else None,
        state_id=state_id,
        district_id=district_id,
    )
    db.add(office)
    try:
        db.flush()

        if office.office_type == "state":
            office.state_id = office.id
        elif office.office_type == "district":
            office.district_id = office.id

        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Generated office or account number code conflicts with an existing office",
        ) from exc
    db.refresh(office)
    return _to_out(db, office)


def list_offices(
    db: Session,
    office_type: str | None = None,
    parent_code: str | None = None,
) -> list[OfficeOut]:
    query = db.query(Office)
    if office_type:
        query = query.filter(Office.office_type == office_type)
    if parent_code:
        parent = db.query(Office).filter(Office.code == parent_code).first()
        if not parent:
            raise HTTPException(status.HTTP_404_NOT_FOUND, f"Parent office {parent_code} not found")
        query = query.filter(Office.parent_id == parent.id)
    offices = query.order_by(Office.id).all()
    return [_to_out(db, office) for office in offices]


def list_active_offices(db: Session) -> list[OfficeOut]:
    offices = db.query(Office).order_by(Office.id).all()
    offices = [office for office in offices if is_office_active(db, office.id)]
    return [_to_out(db, office) for office in offices]


def list_district_branches(db: Session, district_accountant: User) -> list[OfficeOut]:
    district = _district_for_staff(db, district_accountant)
    branches = (
        db.query(Office)
        .filter(
            Office.office_type == "branch",
            Office.district_id == district.id,
        )
        .order_by(Office.id)
        .all()
    )
    return [_to_out(db, branch) for branch in branches]


def get_member_registration_office_options(
    db: Session,
    user: User,
) -> RegistrationOfficeOptionsOut:
    branch = db.get(Office, user.office_id)
    if not branch or branch.office_type != "branch":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to a branch to register members",
        )

    state = db.get(Office, branch.state_id) if branch.state_id else None
    district = db.get(Office, branch.district_id) if branch.district_id else None
    if (
        state is None
        or state.office_type != "state"
        or district is None
        or district.office_type != "district"
        or district.parent_id != state.id
        or branch.parent_id != district.id
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "The assigned branch has an incomplete office hierarchy",
        )

    return RegistrationOfficeOptionsOut(
        states=[RegistrationOfficeOption(code=state.code, name=state.name)],
        districts=[RegistrationOfficeOption(code=district.code, name=district.name)],
        branches=[RegistrationOfficeOption(code=branch.code, name=branch.name)],
    )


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
    if office.office_type == "branch":
        member_prefix = office_member_code_prefix(data.name)
        conflicting_branch = next(
            (
                other
                for other in db.query(Office)
                .filter(
                    Office.office_type == "branch",
                    Office.id != office.id,
                )
                .all()
                if office_member_code_prefix(other.name) == member_prefix
            ),
            None,
        )
        if conflicting_branch:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"Branch name prefix {member_prefix} conflicts with branch {conflicting_branch.code}; branch names must have unique first two letters",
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