import re

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.role import Role
from app.schemas.employee import DesignationOut
from app.schemas.role import RoleCreate


def _to_out(role: Role) -> DesignationOut:
    return DesignationOut(id=role.id, code=role.code, name=role.name)


def list_roles(db: Session) -> list[DesignationOut]:
    roles = db.query(Role).order_by(Role.id).all()
    return [_to_out(role) for role in roles]


def _make_role_code(name: str) -> str:
    code = re.sub(r"[^A-Z0-9]+", "_", name.upper()).strip("_")
    if not code:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "Role name must contain at least one letter or number",
        )
    if code[0].isdigit():
        code = f"ROLE_{code}"
    return code[:50].rstrip("_")


def create_role(db: Session, data: RoleCreate) -> DesignationOut:
    code = _make_role_code(data.name)
    if code == "SUPER_ADMIN":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "SUPER_ADMIN role cannot be created through this endpoint",
        )
    if db.query(Role).filter(Role.code == code).first():
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Role name generates a code that already exists; choose a different name",
        )

    role = Role(code=code, name=data.name)
    db.add(role)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Role name generates a code that already exists; choose a different name",
        ) from exc
    db.refresh(role)
    return _to_out(role)
