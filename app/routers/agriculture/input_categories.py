from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    status,
)
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.agriculture.input_category import AgricultureInputCategory

from app.schemas.agriculture.input_category import (
    InputCategoryCreate,
    InputCategoryUpdate,
    InputCategoryStatusUpdate,
    InputCategoryResponse,
)


router = APIRouter(
    prefix="/agriculture/input-categories",
    tags=["Agriculture - Input Categories"],
)


AGRICULTURE_STAFF_ROLES = [
    "CEO",
    "GM",
    "STATE_MANAGER",
    "STATE_COORDINATOR",
    "DISTRICT_MANAGER",
    "DISTRICT_ACCOUNTANT",
    "BRANCH_MANAGER",
    "BRANCH_ACCOUNTANT",
    "AGRICULTURE_OFFICER",
    "FIELD_ASSISTANT",
]


def check_duplicate_category(
    db: Session,
    category_name: str,
    exclude_id: Optional[int] = None,
):
    query = db.query(AgricultureInputCategory).filter(
        func.lower(AgricultureInputCategory.category_name)
        == category_name.strip().lower()
    )

    if exclude_id is not None:
        query = query.filter(
            AgricultureInputCategory.id != exclude_id
        )

    return query.first()


def get_category_or_404(
    db: Session,
    category_id: int,
):
    category = (
        db.query(AgricultureInputCategory)
        .filter(AgricultureInputCategory.id == category_id)
        .first()
    )

    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Input category not found",
        )

    return category


# ---------------------------------------------------------
# CREATE INPUT CATEGORY
# POST /agriculture/input-categories
# ---------------------------------------------------------

@router.post(
    "/",
    response_model=InputCategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_input_category(
    payload: InputCategoryCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_STAFF_ROLES)),
):
    category_name = payload.category_name.strip()

    existing = check_duplicate_category(
        db,
        category_name,
    )

    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Input category already exists",
        )

    category = AgricultureInputCategory(
        category_name=category_name,
        description=payload.description,
        created_by=current_user.id,
    )

    db.add(category)
    db.commit()
    db.refresh(category)

    return category


# ---------------------------------------------------------
# LIST INPUT CATEGORIES
# GET /agriculture/input-categories
# ---------------------------------------------------------

@router.get(
    "/",
    response_model=list[InputCategoryResponse],
)
def list_input_categories(
    search: Optional[str] = Query(default=None),
    is_active: Optional[bool] = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_STAFF_ROLES)),
):
    query = db.query(AgricultureInputCategory)

    if is_active is not None:
        query = query.filter(
            AgricultureInputCategory.is_active == is_active
        )

    if search:
        search_term = f"%{search.strip()}%"

        query = query.filter(
            or_(
                AgricultureInputCategory.category_name.ilike(search_term),
                AgricultureInputCategory.description.ilike(search_term),
            )
        )

    return (
        query
        .order_by(AgricultureInputCategory.category_name.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )


# ---------------------------------------------------------
# GET INPUT CATEGORY BY ID
# GET /agriculture/input-categories/{category_id}
# ---------------------------------------------------------

@router.get(
    "/{category_id}",
    response_model=InputCategoryResponse,
)
def get_input_category(
    category_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_STAFF_ROLES)),
):
    return get_category_or_404(db, category_id)


# ---------------------------------------------------------
# UPDATE INPUT CATEGORY
# PUT /agriculture/input-categories/{category_id}
# ---------------------------------------------------------

@router.put(
    "/{category_id}",
    response_model=InputCategoryResponse,
)
def update_input_category(
    category_id: int,
    payload: InputCategoryUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_STAFF_ROLES)),
):
    category = get_category_or_404(db, category_id)

    update_data = payload.model_dump(exclude_unset=True)

    if "category_name" in update_data:
        category_name = update_data["category_name"]

        if category_name is not None:
            existing = check_duplicate_category(
                db,
                category_name,
                exclude_id=category_id,
            )

            if existing:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Another input category already uses this name",
                )

            category.category_name = category_name

    if "description" in update_data:
        category.description = update_data["description"]

    category.updated_by = current_user.id

    db.commit()
    db.refresh(category)

    return category


# ---------------------------------------------------------
# ACTIVATE / DEACTIVATE CATEGORY
# PATCH /agriculture/input-categories/{category_id}/status
# ---------------------------------------------------------

@router.patch(
    "/{category_id}/status",
    response_model=InputCategoryResponse,
)
def update_input_category_status(
    category_id: int,
    payload: InputCategoryStatusUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_STAFF_ROLES)),
):
    category = get_category_or_404(db, category_id)

    category.is_active = payload.is_active
    category.updated_by = current_user.id

    db.commit()
    db.refresh(category)

    return category


# ---------------------------------------------------------
# SOFT DELETE CATEGORY
# DELETE /agriculture/input-categories/{category_id}
# ---------------------------------------------------------

@router.delete(
    "/{category_id}",
    status_code=status.HTTP_200_OK,
)
def delete_input_category(
    category_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_STAFF_ROLES)),
):
    category = get_category_or_404(db, category_id)

    category.is_active = False
    category.updated_by = current_user.id

    db.commit()

    return {
        "message": "Input category deactivated successfully",
        "category_id": category.id,
    }