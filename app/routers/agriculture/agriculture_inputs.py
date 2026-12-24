
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy.orm import Session
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.user import User

from app.models.agriculture.agriculture_input import (
    AgricultureInput,
)

from app.models.agriculture.input_category import (
    AgricultureInputCategory,
)

from app.schemas.agriculture.agriculture_input import (
    AgricultureInputCreate,
    AgricultureInputUpdate,
    AgricultureInputResponse,
)


router = APIRouter(
    prefix="/agriculture/inputs",
    tags=["Agriculture - Input Master"],
)


AGRICULTURE_ROLES = [
    "CEO",
    "GM",
    "STATE_MANAGER",
    "STATE_COORDINATOR",
    "DISTRICT_MANAGER",
    "DISTRICT_ACCOUNTANT",
    "FIELD_OFFICER",
    "BRANCH_MANAGER",
    "BRANCH_ACCOUNTANT",
    "AGRICULTURE_OFFICER",
    "FIELD_ASSISTANT",
]


def get_active_category(db: Session, category_id: int):

    category = (
        db.query(AgricultureInputCategory)
        .filter(
            AgricultureInputCategory.id == category_id,
            AgricultureInputCategory.is_active.is_(True),
        )
        .first()
    )

    if not category:
        raise HTTPException(
            status_code=400,
            detail="Invalid or inactive input category",
        )

    return category


def get_input_or_404(db: Session, input_id: int):

    item = (
        db.query(AgricultureInput)
        .filter(AgricultureInput.id == input_id)
        .first()
    )

    if not item:
        raise HTTPException(
            status_code=404,
            detail="Agriculture input not found",
        )

    return item


def check_duplicate_input(
    db: Session,
    input_name: str,
    category_id: int,
    exclude_id: Optional[int] = None,
):

    query = db.query(AgricultureInput).filter(
        func.lower(
            func.trim(AgricultureInput.input_name)
        ) == input_name.strip().lower(),
        AgricultureInput.category_id == category_id,
    )

    if exclude_id is not None:
        query = query.filter(
            AgricultureInput.id != exclude_id
        )

    if query.first():
        raise HTTPException(
            status_code=409,
            detail=(
                "This input name already exists "
                "under the selected category"
            ),
        )


def serialize_input(db: Session, item: AgricultureInput):

    category = (
        db.query(AgricultureInputCategory)
        .filter(
            AgricultureInputCategory.id == item.category_id
        )
        .first()
    )

    return {
        "id": item.id,
        "input_code": item.input_code,
        "input_name": item.input_name,
        "category_id": item.category_id,
        "category_name": category.category_name if category else None,
        "unit": item.unit,
        "description": item.description,
        "status": item.status,
        "created_by": item.created_by,
        "updated_by": item.updated_by,
        "created_at": item.created_at,
        "updated_at": item.updated_at,
    }


# ---------------------------------------------------------
# GET ACTIVE INPUT CATEGORIES
# ---------------------------------------------------------

@router.get("/categories")
def get_input_categories(
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    categories = (
        db.query(AgricultureInputCategory)
        .filter(
            AgricultureInputCategory.is_active.is_(True)
        )
        .order_by(AgricultureInputCategory.category_name.asc())
        .all()
    )

    return [
        {
            "id": category.id,
            "name": category.category_name,
        }
        for category in categories
    ]


# ---------------------------------------------------------
# CREATE AGRICULTURE INPUT
# ---------------------------------------------------------

@router.post(
    "/",
    response_model=AgricultureInputResponse,
    status_code=201,
)
def create_agriculture_input(
    data: AgricultureInputCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):

    get_active_category(db, data.category_id)

    check_duplicate_input(
        db=db,
        input_name=data.input_name,
        category_id=data.category_id,
    )

    item = AgricultureInput(
        input_name=data.input_name,
        category_id=data.category_id,
        unit=data.unit,
        description=data.description,
        status="ACTIVE",
        created_by=current_user.id,
    )

    db.add(item)

    try:
        db.commit()
        db.refresh(item)

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Input code or input record already exists",
        )

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to create agriculture input",
        )

    return serialize_input(db, item)


# ---------------------------------------------------------
# LIST AGRICULTURE INPUTS
# ---------------------------------------------------------

@router.get(
    "/",
    response_model=list[AgricultureInputResponse],
)
def list_agriculture_inputs(
    search: Optional[str] = Query(None),
    category_id: Optional[int] = Query(None, gt=0),
    unit: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):

    query = db.query(AgricultureInput)

    if search:
        search_value = f"%{search.strip()}%"

        query = query.filter(
            or_(
                AgricultureInput.input_code.ilike(search_value),
                AgricultureInput.input_name.ilike(search_value),
            )
        )

    if category_id is not None:
        query = query.filter(
            AgricultureInput.category_id == category_id
        )

    if unit:
        query = query.filter(
            func.upper(AgricultureInput.unit)
            == unit.strip().upper()
        )

    if status:
        query = query.filter(
            func.lower(AgricultureInput.status)
            == status.strip().lower()
        )

    items = (
        query
        .order_by(AgricultureInput.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return [
        serialize_input(db, item)
        for item in items
    ]


# ---------------------------------------------------------
# GET SINGLE AGRICULTURE INPUT
# ---------------------------------------------------------

@router.get(
    "/{input_id}",
    response_model=AgricultureInputResponse,
)
def get_agriculture_input(
    input_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):

    item = get_input_or_404(db, input_id)

    return serialize_input(db, item)


# ---------------------------------------------------------
# UPDATE AGRICULTURE INPUT
# ---------------------------------------------------------

@router.put(
    "/{input_id}",
    response_model=AgricultureInputResponse,
)
def update_agriculture_input(
    input_id: int,
    data: AgricultureInputUpdate,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):

    item = get_input_or_404(db, input_id)

    update_data = data.model_dump(exclude_unset=True)

    new_name = update_data.get(
        "input_name",
        item.input_name,
    )

    new_category_id = update_data.get(
        "category_id",
        item.category_id,
    )

    if "category_id" in update_data:
        get_active_category(db, new_category_id)

    if (
        "input_name" in update_data
        or "category_id" in update_data
    ):
        check_duplicate_input(
            db=db,
            input_name=new_name,
            category_id=new_category_id,
            exclude_id=item.id,
        )

    for field, value in update_data.items():
        setattr(item, field, value)

    item.updated_by = current_user.id

    try:
        db.commit()
        db.refresh(item)

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Unable to update: duplicate input record",
        )

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to update agriculture input",
        )

    return serialize_input(db, item)


# ---------------------------------------------------------
# DEACTIVATE AGRICULTURE INPUT
# ---------------------------------------------------------

@router.delete("/{input_id}")
def deactivate_agriculture_input(
    input_id: int,

    db: Session = Depends(get_db),

    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):

    item = get_input_or_404(db, input_id)

    if item.status == "INACTIVE":
        raise HTTPException(
            status_code=400,
            detail="Agriculture input is already inactive",
        )

    item.status = "INACTIVE"
    item.updated_by = current_user.id

    try:
        db.commit()

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Unable to deactivate agriculture input",
        )

    return {
        "message": "Agriculture input deactivated successfully",
        "input_id": item.id,
        "input_code": item.input_code,
    }
