
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy.orm import Session
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.user import User
from app.models.agriculture.crop import AgricultureCrop

from app.schemas.agriculture.crop import (
    CropCreate,
    CropUpdate,
    CropResponse,
)


router = APIRouter(
    prefix="/agriculture/crops",
    tags=["Agriculture - Crop Master"],
)


# Roles allowed to manage/view crop master.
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


# ---------------------------------------------------------
# 1. CREATE CROP
# ---------------------------------------------------------

@router.post(
    "/",
    response_model=CropResponse,
    status_code=201,
)
def create_crop(
    data: CropCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    crop_code = data.crop_code.strip().upper()
    crop_name = data.crop_name.strip()

    if not crop_code or not crop_name:
        raise HTTPException(
            status_code=400,
            detail="Crop code and crop name are required",
        )

    existing_crop = (
        db.query(AgricultureCrop)
        .filter(
            AgricultureCrop.crop_code == crop_code
        )
        .first()
    )

    if existing_crop:
        raise HTTPException(
            status_code=409,
            detail="Crop code already exists",
        )

    crop = AgricultureCrop(
        crop_code=crop_code,
        crop_name=crop_name,
        crop_category=data.crop_category.strip(),
        description=data.description,
        duration_days=data.duration_days,
        created_by=current_user.id,
    )

    db.add(crop)

    try:
        db.commit()
        db.refresh(crop)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Crop code already exists",
        )

    return crop


# ---------------------------------------------------------
# 2. LIST CROPS
# ---------------------------------------------------------

@router.get(
    "/",
    response_model=list[CropResponse],
)
def list_crops(
    search: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    is_active: Optional[bool] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    query = db.query(AgricultureCrop)

    if search:
        search_value = f"%{search.strip()}%"

        query = query.filter(
            or_(
                AgricultureCrop.crop_code.ilike(search_value),
                AgricultureCrop.crop_name.ilike(search_value),
                AgricultureCrop.crop_category.ilike(search_value),
            )
        )

    if category:
        query = query.filter(
            AgricultureCrop.crop_category.ilike(
                category.strip()
            )
        )

    if is_active is not None:
        query = query.filter(
            AgricultureCrop.is_active == is_active
        )

    return (
        query
        .order_by(AgricultureCrop.crop_name.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )


# ---------------------------------------------------------
# 3. GET CROP BY ID
# ---------------------------------------------------------

@router.get(
    "/{crop_id}",
    response_model=CropResponse,
)
def get_crop(
    crop_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    crop = (
        db.query(AgricultureCrop)
        .filter(AgricultureCrop.id == crop_id)
        .first()
    )

    if not crop:
        raise HTTPException(
            status_code=404,
            detail="Crop not found",
        )

    return crop


# ---------------------------------------------------------
# 4. UPDATE CROP
# ---------------------------------------------------------

@router.put(
    "/{crop_id}",
    response_model=CropResponse,
)
def update_crop(
    crop_id: int,
    data: CropUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    crop = (
        db.query(AgricultureCrop)
        .filter(AgricultureCrop.id == crop_id)
        .first()
    )

    if not crop:
        raise HTTPException(
            status_code=404,
            detail="Crop not found",
        )

    update_data = data.model_dump(exclude_unset=True)

    if "crop_code" in update_data:
        if update_data["crop_code"] is None:
            raise HTTPException(
                status_code=400,
                detail="Crop code cannot be null",
            )

        update_data["crop_code"] = (
            update_data["crop_code"].strip().upper()
        )

        duplicate = (
            db.query(AgricultureCrop)
            .filter(
                AgricultureCrop.crop_code
                == update_data["crop_code"],
                AgricultureCrop.id != crop_id,
            )
            .first()
        )

        if duplicate:
            raise HTTPException(
                status_code=409,
                detail="Crop code already exists",
            )

    if "crop_name" in update_data:
        if update_data["crop_name"] is None:
            raise HTTPException(
                status_code=400,
                detail="Crop name cannot be null",
            )

        update_data["crop_name"] = (
            update_data["crop_name"].strip()
        )

    if "crop_category" in update_data:
        if update_data["crop_category"] is None:
            raise HTTPException(
                status_code=400,
                detail="Crop category cannot be null",
            )

        update_data["crop_category"] = (
            update_data["crop_category"].strip()
        )

    for field, value in update_data.items():
        setattr(crop, field, value)

    crop.updated_by = current_user.id

    try:
        db.commit()
        db.refresh(crop)

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Could not update crop because of a duplicate value",
        )

    return crop


# ---------------------------------------------------------
# 5. ACTIVATE / DEACTIVATE CROP
# ---------------------------------------------------------

@router.patch(
    "/{crop_id}/status",
    response_model=CropResponse,
)
def update_crop_status(
    crop_id: int,
    is_active: bool = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    crop = (
        db.query(AgricultureCrop)
        .filter(AgricultureCrop.id == crop_id)
        .first()
    )

    if not crop:
        raise HTTPException(
            status_code=404,
            detail="Crop not found",
        )

    crop.is_active = is_active
    crop.updated_by = current_user.id

    db.commit()
    db.refresh(crop)

    return crop


# ---------------------------------------------------------
# 6. DELETE CROP (SOFT DELETE)
# ---------------------------------------------------------

@router.delete("/{crop_id}")
def deactivate_crop(
    crop_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    crop = (
        db.query(AgricultureCrop)
        .filter(AgricultureCrop.id == crop_id)
        .first()
    )

    if not crop:
        raise HTTPException(
            status_code=404,
            detail="Crop not found",
        )

    if not crop.is_active:
        return {
            "message": "Crop is already inactive",
            "crop_id": crop.id,
        }

    crop.is_active = False
    crop.updated_by = current_user.id

    db.commit()

    return {
        "message": "Crop deactivated successfully",
        "crop_id": crop.id,
    }
