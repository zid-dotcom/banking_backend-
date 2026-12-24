
from datetime import datetime
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.agriculture.cultivation import AgricultureCultivation
from app.models.agriculture.land_detail import AgricultureLandDetail
from app.models.agriculture.crop import AgricultureCrop

from app.schemas.agriculture.cultivation import (
    CultivationCreate,
    CultivationUpdate,
    CultivationStatusUpdate,
    CultivationResponse,
)


router = APIRouter(
    prefix="/agriculture/cultivations",
    tags=["Agriculture - Cultivation Management"],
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


def get_land(db: Session, land_id: int):

    land = db.query(AgricultureLandDetail).filter(
        AgricultureLandDetail.id == land_id
    ).first()

    if not land:
        raise HTTPException(
            status_code=404,
            detail="Agriculture land not found",
        )

    return land


def validate_farmer_land(
    db: Session,
    farmer_id: int,
    land_id: int,
):

    land = get_land(db, land_id)

    if land.farmer_id != farmer_id:
        raise HTTPException(
            status_code=400,
            detail="Selected land does not belong to this farmer",
        )

    return land


def get_crop(db: Session, crop_id: int):

    crop = db.query(AgricultureCrop).filter(
        AgricultureCrop.id == crop_id
    ).first()

    if not crop:
        raise HTTPException(
            status_code=404,
            detail="Crop not found",
        )

    if not crop.is_active:
        raise HTTPException(
            status_code=400,
            detail="Selected crop is inactive",
        )

    return crop


def get_cultivation(db: Session, cultivation_id: int):

    cultivation = db.query(AgricultureCultivation).filter(
        AgricultureCultivation.id == cultivation_id
    ).first()

    if not cultivation:
        raise HTTPException(
            status_code=404,
            detail="Cultivation record not found",
        )

    return cultivation


# ---------------------------------------------------------
# CREATE CULTIVATION
# ---------------------------------------------------------

@router.post(
    "",
    response_model=CultivationResponse,
    status_code=201,
    dependencies=[
        Depends(require_roles(*AGRICULTURE_STAFF_ROLES))
    ],
)
def create_cultivation(
    payload: CultivationCreate,
    db: Session = Depends(get_db),
):

    validate_farmer_land(
        db,
        payload.farmer_id,
        payload.land_id,
    )

    get_crop(db, payload.crop_id)

    cultivation = AgricultureCultivation(
        farmer_id=payload.farmer_id,
        land_id=payload.land_id,
        crop_id=payload.crop_id,
        season=payload.season,
        financial_year=payload.financial_year,
        start_date=payload.start_date,
        expected_harvest_date=payload.expected_harvest_date,
        cultivated_area=payload.cultivated_area,
        area_unit=payload.area_unit,
        expected_yield=payload.expected_yield,
        yield_unit=payload.yield_unit,
        remarks=payload.remarks,
        status="DRAFT",
    )

    try:
        db.add(cultivation)
        db.commit()
        db.refresh(cultivation)

        return cultivation

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to create cultivation",
        )


# ---------------------------------------------------------
# LIST ALL CULTIVATIONS
# ---------------------------------------------------------

@router.get(
    "",
    response_model=list[CultivationResponse],
    dependencies=[
        Depends(require_roles(*AGRICULTURE_STAFF_ROLES))
    ],
)
def list_cultivations(
    farmer_id: Optional[int] = None,
    land_id: Optional[int] = None,
    crop_id: Optional[int] = None,
    status: Optional[str] = None,
    search: Optional[str] = None,

    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),

    db: Session = Depends(get_db),
):

    query = db.query(AgricultureCultivation)

    if farmer_id is not None:
        query = query.filter(
            AgricultureCultivation.farmer_id == farmer_id
        )

    if land_id is not None:
        query = query.filter(
            AgricultureCultivation.land_id == land_id
        )

    if crop_id is not None:
        query = query.filter(
            AgricultureCultivation.crop_id == crop_id
        )

    if status:
        query = query.filter(
            AgricultureCultivation.status == status.strip().upper()
        )

    if search:
        search_value = f"%{search.strip()}%"

        query = query.filter(
            or_(
                AgricultureCultivation.cultivation_code.ilike(
                    search_value
                ),
                AgricultureCultivation.remarks.ilike(
                    search_value
                ),
            )
        )

    return (
        query
        .order_by(AgricultureCultivation.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


# ---------------------------------------------------------
# GET SINGLE CULTIVATION
# ---------------------------------------------------------

@router.get(
    "/{cultivation_id}",
    response_model=CultivationResponse,
    dependencies=[
        Depends(require_roles(*AGRICULTURE_STAFF_ROLES))
    ],
)
def get_cultivation_by_id(
    cultivation_id: int,
    db: Session = Depends(get_db),
):

    return get_cultivation(db, cultivation_id)


# ---------------------------------------------------------
# FARMER-WISE CULTIVATIONS
# ---------------------------------------------------------

@router.get(
    "/farmer/{farmer_id}",
    response_model=list[CultivationResponse],
    dependencies=[
        Depends(require_roles(*AGRICULTURE_STAFF_ROLES))
    ],
)
def get_farmer_cultivations(
    farmer_id: int,
    db: Session = Depends(get_db),
):

    return (
        db.query(AgricultureCultivation)
        .filter(
            AgricultureCultivation.farmer_id == farmer_id
        )
        .order_by(AgricultureCultivation.id.desc())
        .all()
    )


# ---------------------------------------------------------
# LAND-WISE CULTIVATIONS
# ---------------------------------------------------------

@router.get(
    "/land/{land_id}",
    response_model=list[CultivationResponse],
    dependencies=[
        Depends(require_roles(*AGRICULTURE_STAFF_ROLES))
    ],
)
def get_land_cultivations(
    land_id: int,
    db: Session = Depends(get_db),
):

    return (
        db.query(AgricultureCultivation)
        .filter(
            AgricultureCultivation.land_id == land_id
        )
        .order_by(AgricultureCultivation.id.desc())
        .all()
    )


# ---------------------------------------------------------
# CROP-WISE CULTIVATIONS
# ---------------------------------------------------------

@router.get(
    "/crop/{crop_id}",
    response_model=list[CultivationResponse],
    dependencies=[
        Depends(require_roles(*AGRICULTURE_STAFF_ROLES))
    ],
)
def get_crop_cultivations(
    crop_id: int,
    db: Session = Depends(get_db),
):

    return (
        db.query(AgricultureCultivation)
        .filter(
            AgricultureCultivation.crop_id == crop_id
        )
        .order_by(AgricultureCultivation.id.desc())
        .all()
    )


# ---------------------------------------------------------
# UPDATE CULTIVATION
# ---------------------------------------------------------

@router.put(
    "/{cultivation_id}",
    response_model=CultivationResponse,
    dependencies=[
        Depends(require_roles(*AGRICULTURE_STAFF_ROLES))
    ],
)
def update_cultivation(
    cultivation_id: int,
    payload: CultivationUpdate,
    db: Session = Depends(get_db),
):

    cultivation = get_cultivation(db, cultivation_id)

    if cultivation.status in ("APPROVED", "COMPLETED", "CANCELLED"):
        raise HTTPException(
            status_code=400,
            detail="Approved, completed or cancelled cultivation cannot be edited",
        )

    update_data = payload.model_dump(exclude_unset=True)

    farmer_id = cultivation.farmer_id
    land_id = update_data.get("land_id", cultivation.land_id)

    validate_farmer_land(
        db,
        farmer_id,
        land_id,
    )

    crop_id = update_data.get("crop_id", cultivation.crop_id)
    get_crop(db, crop_id)

    final_start = update_data.get(
        "start_date",
        cultivation.start_date,
    )

    final_harvest = update_data.get(
        "expected_harvest_date",
        cultivation.expected_harvest_date,
    )

    if final_harvest and final_harvest < final_start:
        raise HTTPException(
            status_code=400,
            detail="Expected harvest date cannot be before start date",
        )

    for field, value in update_data.items():
        setattr(cultivation, field, value)

    cultivation.status = "DRAFT"

    try:
        db.commit()
        db.refresh(cultivation)

        return cultivation

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to update cultivation",
        )


# ---------------------------------------------------------
# SUBMIT CULTIVATION FOR APPROVAL
# ---------------------------------------------------------

@router.patch(
    "/{cultivation_id}/submit",
    response_model=CultivationResponse,
    dependencies=[
        Depends(require_roles(*AGRICULTURE_STAFF_ROLES))
    ],
)
def submit_cultivation(
    cultivation_id: int,
    db: Session = Depends(get_db),
):

    cultivation = get_cultivation(db, cultivation_id)

    if cultivation.status not in ("DRAFT", "REJECTED"):
        raise HTTPException(
            status_code=400,
            detail="Only draft or rejected cultivation can be submitted",
        )

    cultivation.status = "SUBMITTED"
    cultivation.rejection_reason = None

    try:
        db.commit()
        db.refresh(cultivation)

        return cultivation

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to submit cultivation",
        )


# ---------------------------------------------------------
# APPROVE / REJECT / COMPLETE / CANCEL
# ---------------------------------------------------------

@router.patch(
    "/{cultivation_id}/status",
    response_model=CultivationResponse,
    dependencies=[
        Depends(require_roles(*AGRICULTURE_STAFF_ROLES))
    ],
)
def update_cultivation_status(
    cultivation_id: int,
    payload: CultivationStatusUpdate,
    db: Session = Depends(get_db),
):

    cultivation = get_cultivation(db, cultivation_id)

    new_status = payload.status

    allowed_transitions = {
        "DRAFT": {"CANCELLED"},
        "SUBMITTED": {"APPROVED", "REJECTED", "CANCELLED"},
        "REJECTED": {"SUBMITTED", "CANCELLED"},
        "APPROVED": {"COMPLETED", "CANCELLED"},
        "COMPLETED": set(),
        "CANCELLED": set(),
    }

    if new_status not in allowed_transitions.get(
        cultivation.status,
        set(),
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                f"Cannot change cultivation status "
                f"from {cultivation.status} to {new_status}"
            ),
        )

    cultivation.status = new_status

    if new_status == "REJECTED":
        cultivation.rejection_reason = payload.rejection_reason

    if new_status == "APPROVED":
        cultivation.approved_at = datetime.utcnow()

    if new_status == "COMPLETED":
        if not cultivation.actual_harvest_date:
            raise HTTPException(
                status_code=400,
                detail="Actual harvest date is required before completion",
            )

    try:
        db.commit()
        db.refresh(cultivation)

        return cultivation

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Failed to update cultivation status",
        )
