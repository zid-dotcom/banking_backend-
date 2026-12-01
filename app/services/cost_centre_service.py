import re
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.cost_centre import CostCentre
from app.models.office import Office
from app.models.role import Role
from app.models.user import User
from app.schemas.cost_centre import (
    BranchOfficeOut,
    CostCentreCreate,
    CostCentreCreatedBy,
    CostCentreOut,
    CostCentreSummary,
)


def _creator_out(db: Session, cost_centre: CostCentre) -> CostCentreCreatedBy:
    creator = db.get(User, cost_centre.created_by)
    if not creator:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Cost-centre creator not found")
    role = db.get(Role, creator.role_id)
    if not role:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Cost-centre creator role not found")
    return CostCentreCreatedBy(
        full_name=creator.full_name,
        username=creator.username,
        role_code=role.code,
        role_name=role.name,
    )


def to_summary(db: Session, cost_centre: CostCentre) -> CostCentreSummary:
    return CostCentreSummary(
        id=cost_centre.id,
        code=cost_centre.code,
        name=cost_centre.name,
        locked=cost_centre.locked_at is not None,
        created_at=cost_centre.created_at,
        created_by=_creator_out(db, cost_centre),
    )


def _to_out(db: Session, cost_centre: CostCentre) -> CostCentreOut:
    branch = (
        db.get(Office, cost_centre.branch_office_id)
        if cost_centre.branch_office_id is not None
        else None
    )
    parent = db.get(Office, branch.parent_id) if branch and branch.parent_id else None
    state = db.get(Office, branch.state_id) if branch and branch.state_id else None
    district = db.get(Office, branch.district_id) if branch and branch.district_id else None
    return CostCentreOut(
        **to_summary(db, cost_centre).model_dump(),
        branch_office_code=branch.code if branch else None,
        branch_office_name=branch.name if branch else None,
        branch_office=(
            BranchOfficeOut(
                id=branch.id,
                code=branch.code,
                name=branch.name,
                office_type=branch.office_type,
                parent_code=parent.code if parent else None,
                state_code=state.code if state else None,
                state_name=state.name if state else None,
                district_code=district.code if district else None,
                district_name=district.name if district else None,
                status=branch.status,
            )
            if branch
            else None
        ),
    )


def create_cost_centre(
    db: Session,
    data: CostCentreCreate,
    created_by: User,
) -> CostCentreOut:
    codes = db.query(CostCentre.code).all()
    sequences = [
        int(match.group(1))
        for (code,) in codes
        if (match := re.fullmatch(r"CC-(\d+)", code))
    ]
    code = f"CC-{max(sequences, default=0) + 1:04d}"
    cost_centre = CostCentre(
        code=code,
        name=data.name.strip(),
        created_by=created_by.id,
    )
    db.add(cost_centre)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cost-centre code conflict; retry the request",
        ) from exc
    db.refresh(cost_centre)
    return _to_out(db, cost_centre)


def list_cost_centres(db: Session) -> list[CostCentreOut]:
    return [
        _to_out(db, cost_centre)
        for cost_centre in db.query(CostCentre).order_by(CostCentre.id).all()
    ]


def get_cost_centre(db: Session, code: str) -> CostCentreOut:
    cost_centre = db.query(CostCentre).filter(CostCentre.code == code).first()
    if not cost_centre:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cost centre not found")
    return _to_out(db, cost_centre)


def delete_cost_centre(db: Session, code: str) -> None:
    cost_centre = (
        db.query(CostCentre)
        .filter(CostCentre.code == code)
        .with_for_update()
        .first()
    )
    if not cost_centre:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cost centre not found")
    if cost_centre.locked_at is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cannot delete cost centre because it has financial activity",
        )

    db.delete(cost_centre)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cannot delete cost centre because it is referenced by other records",
        ) from exc


def _get_active_branch(db: Session, branch_code: str) -> Office:
    branch = db.query(Office).filter(Office.code == branch_code).first()
    if not branch:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"Branch office {branch_code} not found")
    if branch.office_type != "branch":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "A cost centre can only be assigned to a branch office",
        )
    if not is_office_active(db, branch.id):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Branch office is not active")
    return branch


def assign_cost_centre(
    db: Session,
    code: str,
    branch_code: str,
) -> CostCentreOut:
    cost_centre = (
        db.query(CostCentre)
        .filter(CostCentre.code == code)
        .with_for_update()
        .first()
    )
    if not cost_centre:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cost centre not found")
    if cost_centre.branch_office_id is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cost centre is already assigned to a branch")
    if cost_centre.locked_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Cost centre is locked after financial activity")

    branch = _get_active_branch(db, branch_code)
    branch_has_cost_centre = (
        db.query(CostCentre)
        .filter(CostCentre.branch_office_id == branch.id)
        .first()
    )
    if branch_has_cost_centre:
        raise HTTPException(status.HTTP_409_CONFLICT, "Branch already has a cost centre")

    cost_centre.branch_office_id = branch.id
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cost centre or branch was assigned concurrently; refresh and try again",
        ) from exc
    db.refresh(cost_centre)
    return _to_out(db, cost_centre)


def correct_cost_centre_branch(
    db: Session,
    code: str,
    branch_code: str,
) -> CostCentreOut:
    cost_centre = (
        db.query(CostCentre)
        .filter(CostCentre.code == code)
        .with_for_update()
        .first()
    )
    if not cost_centre:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cost centre not found")
    if cost_centre.branch_office_id is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Cost centre is not assigned yet; use the assign endpoint",
        )
    if cost_centre.locked_at is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cost-centre assignment cannot change after financial activity",
        )

    branch = _get_active_branch(db, branch_code)
    if cost_centre.branch_office_id == branch.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Cost centre is already assigned to this branch")

    other_cost_centre = (
        db.query(CostCentre)
        .filter(
            CostCentre.branch_office_id == branch.id,
            CostCentre.id != cost_centre.id,
        )
        .first()
    )
    if other_cost_centre:
        raise HTTPException(status.HTTP_409_CONFLICT, "Branch already has another cost centre")

    cost_centre.branch_office_id = branch.id
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Branch already has a cost centre; refresh and try again",
        ) from exc
    db.refresh(cost_centre)
    return _to_out(db, cost_centre)


def lock_cost_centre_for_branch(db: Session, branch_office_id: int) -> None:
    cost_centre = (
        db.query(CostCentre)
        .filter(CostCentre.branch_office_id == branch_office_id)
        .with_for_update()
        .first()
    )
    if not cost_centre:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Branch has no cost centre; financial activity cannot be recorded",
        )
    if cost_centre.locked_at is None:
        cost_centre.locked_at = datetime.utcnow()
