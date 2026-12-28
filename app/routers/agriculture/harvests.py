
from datetime import datetime
from decimal import Decimal
from typing import Optional

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.agriculture.cultivation import AgricultureCultivation
from app.models.agriculture.harvest import AgricultureHarvest

from app.schemas.agriculture.harvest import (
    HarvestCreate,
    HarvestUpdate,
    HarvestStatusUpdate,
    HarvestResponse,
    HarvestSummaryResponse,
)


router = APIRouter(
    prefix="/agriculture/harvests",
    tags=["Agriculture - Harvest Management"],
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


# ---------------------------------------------------------
# HELPER: GET CULTIVATION
# ---------------------------------------------------------

def get_cultivation(
    db: Session,
    cultivation_id: int,
):

    cultivation = db.query(AgricultureCultivation).filter(
        AgricultureCultivation.id == cultivation_id
    ).first()

    if not cultivation:
        raise HTTPException(
            status_code=404,
            detail="Cultivation record not found",
        )

    if cultivation.status != "APPROVED":
        raise HTTPException(
            status_code=400,
            detail="Harvest can only be registered for approved cultivation",
        )

    return cultivation


# ---------------------------------------------------------
# HELPER: GET HARVEST
# ---------------------------------------------------------

def get_harvest(
    db: Session,
    harvest_id: int,
):

    harvest = db.query(AgricultureHarvest).filter(
        AgricultureHarvest.id == harvest_id
    ).first()

    if not harvest:
        raise HTTPException(
            status_code=404,
            detail="Harvest record not found",
        )

    return harvest


# ---------------------------------------------------------
# HELPER: VALIDATE HARVEST QUANTITIES
# ---------------------------------------------------------

def validate_quantities(
    harvested_quantity,
    marketable_quantity,
    damaged_quantity,
    rejected_quantity,
):

    harvested = Decimal(str(harvested_quantity))

    marketable = Decimal(str(marketable_quantity))
    damaged = Decimal(str(damaged_quantity))
    rejected = Decimal(str(rejected_quantity))

    if harvested <= 0:
        raise HTTPException(
            status_code=400,
            detail="Harvested quantity must be greater than zero",
        )

    if min(marketable, damaged, rejected) < 0:
        raise HTTPException(
            status_code=400,
            detail="Harvest quantities cannot be negative",
        )

    if marketable + damaged + rejected > harvested:
        raise HTTPException(
            status_code=400,
            detail="Classified quantities cannot exceed harvested quantity",
        )


# ---------------------------------------------------------
# CREATE HARVEST
# ---------------------------------------------------------

@router.post(
    "",
    response_model=HarvestResponse,
    status_code=201,
    dependencies=[
        Depends(require_roles(*AGRICULTURE_ROLES))
    ],
)
def create_harvest(
    payload: HarvestCreate,
    db: Session = Depends(get_db),
):

    cultivation = get_cultivation(
        db,
        payload.cultivation_id,
    )

    # Ensure harvest unit matches cultivation yield unit.
    cultivation_unit = (
        getattr(cultivation, "yield_unit", None) or "KG"
    ).upper()

    if cultivation_unit != payload.unit:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Harvest unit must match cultivation yield unit: "
                f"{cultivation_unit}"
            ),
        )

    if payload.harvest_date < cultivation.start_date:
        raise HTTPException(
            status_code=400,
            detail="Harvest date cannot be before cultivation start date",
        )

    validate_quantities(
        payload.harvested_quantity,
        payload.marketable_quantity,
        payload.damaged_quantity,
        payload.rejected_quantity,
    )

    harvest = AgricultureHarvest(
        cultivation_id=payload.cultivation_id,
        harvest_date=payload.harvest_date,
        harvested_quantity=payload.harvested_quantity,
        marketable_quantity=payload.marketable_quantity,
        damaged_quantity=payload.damaged_quantity,
        rejected_quantity=payload.rejected_quantity,
        unit=payload.unit,
        quality_grade=payload.quality_grade,
        moisture_percentage=payload.moisture_percentage,
        storage_type=payload.storage_type,
        storage_location=payload.storage_location,
        storage_remarks=payload.storage_remarks,
        remarks=payload.remarks,
        status="DRAFT",
    )

    try:
        db.add(harvest)
        db.commit()
        db.refresh(harvest)

        return harvest

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Failed to create harvest record",
        )


# ---------------------------------------------------------
# LIST ALL HARVESTS
# ---------------------------------------------------------

@router.get(
    "",
    response_model=list[HarvestResponse],
    dependencies=[
        Depends(require_roles(*AGRICULTURE_ROLES))
    ],
)
def list_harvests(
    cultivation_id: Optional[int] = None,
    farmer_id: Optional[int] = None,
    status: Optional[str] = None,
    quality_grade: Optional[str] = None,

    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),

    db: Session = Depends(get_db),
):

    query = db.query(AgricultureHarvest)

    if cultivation_id is not None:
        query = query.filter(
            AgricultureHarvest.cultivation_id == cultivation_id
        )

    if farmer_id is not None:
        query = query.join(
            AgricultureCultivation,
            AgricultureHarvest.cultivation_id
            == AgricultureCultivation.id,
        ).filter(
            AgricultureCultivation.farmer_id == farmer_id
        )

    if status:
        query = query.filter(
            AgricultureHarvest.status == status.strip().upper()
        )

    if quality_grade:
        query = query.filter(
            AgricultureHarvest.quality_grade
            == quality_grade.strip().upper()
        )

    return (
        query
        .order_by(
            AgricultureHarvest.harvest_date.desc(),
            AgricultureHarvest.id.desc(),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )


# ---------------------------------------------------------
# FARMER-WISE HARVEST
# ---------------------------------------------------------

@router.get(
    "/farmer/{farmer_id}",
    response_model=list[HarvestResponse],
    dependencies=[
        Depends(require_roles(*AGRICULTURE_ROLES))
    ],
)
def get_farmer_harvests(
    farmer_id: int,
    db: Session = Depends(get_db),
):

    return (
        db.query(AgricultureHarvest)
        .join(
            AgricultureCultivation,
            AgricultureHarvest.cultivation_id
            == AgricultureCultivation.id,
        )
        .filter(
            AgricultureCultivation.farmer_id == farmer_id
        )
        .order_by(AgricultureHarvest.harvest_date.desc())
        .all()
    )


# ---------------------------------------------------------
# CULTIVATION-WISE HARVEST
# ---------------------------------------------------------

@router.get(
    "/cultivation/{cultivation_id}",
    response_model=list[HarvestResponse],
    dependencies=[
        Depends(require_roles(*AGRICULTURE_ROLES))
    ],
)
def get_cultivation_harvests(
    cultivation_id: int,
    db: Session = Depends(get_db),
):

    cultivation = db.query(AgricultureCultivation).filter(
        AgricultureCultivation.id == cultivation_id
    ).first()

    if not cultivation:
        raise HTTPException(
            status_code=404,
            detail="Cultivation not found",
        )

    return (
        db.query(AgricultureHarvest)
        .filter(
            AgricultureHarvest.cultivation_id == cultivation_id
        )
        .order_by(AgricultureHarvest.harvest_date.desc())
        .all()
    )


# ---------------------------------------------------------
# HARVEST SUMMARY
# ---------------------------------------------------------

@router.get(
    "/summary/cultivation/{cultivation_id}",
    response_model=HarvestSummaryResponse,
    dependencies=[
        Depends(require_roles(*AGRICULTURE_ROLES))
    ],
)
def get_harvest_summary(
    cultivation_id: int,
    db: Session = Depends(get_db),
):

    cultivation = db.query(AgricultureCultivation).filter(
        AgricultureCultivation.id == cultivation_id
    ).first()

    if not cultivation:
        raise HTTPException(
            status_code=404,
            detail="Cultivation not found",
        )

    result = db.query(
        func.count(AgricultureHarvest.id).label("total_records"),
        func.coalesce(
            func.sum(AgricultureHarvest.harvested_quantity), 0
        ).label("harvested"),
        func.coalesce(
            func.sum(AgricultureHarvest.marketable_quantity), 0
        ).label("marketable"),
        func.coalesce(
            func.sum(AgricultureHarvest.damaged_quantity), 0
        ).label("damaged"),
        func.coalesce(
            func.sum(AgricultureHarvest.rejected_quantity), 0
        ).label("rejected"),
    ).filter(
        AgricultureHarvest.cultivation_id == cultivation_id,
        AgricultureHarvest.status == "APPROVED",
    ).first()

    return HarvestSummaryResponse(
        cultivation_id=cultivation_id,
        total_harvest_records=result.total_records,
        total_harvested_quantity=result.harvested,
        total_marketable_quantity=result.marketable,
        total_damaged_quantity=result.damaged,
        total_rejected_quantity=result.rejected,
        unit=getattr(cultivation, "yield_unit", None) or "KG",
    )


# ---------------------------------------------------------
# GET SINGLE HARVEST
# ---------------------------------------------------------

@router.get(
    "/{harvest_id}",
    response_model=HarvestResponse,
    dependencies=[
        Depends(require_roles(*AGRICULTURE_ROLES))
    ],
)
def get_harvest_by_id(
    harvest_id: int,
    db: Session = Depends(get_db),
):

    return get_harvest(db, harvest_id)


# ---------------------------------------------------------
# UPDATE HARVEST
# ---------------------------------------------------------

@router.put(
    "/{harvest_id}",
    response_model=HarvestResponse,
    dependencies=[
        Depends(require_roles(*AGRICULTURE_ROLES))
    ],
)
def update_harvest(
    harvest_id: int,
    payload: HarvestUpdate,
    db: Session = Depends(get_db),
):

    harvest = get_harvest(db, harvest_id)

    if harvest.status not in ("DRAFT", "REJECTED"):
        raise HTTPException(
            status_code=400,
            detail="Only draft or rejected harvest records can be updated",
        )

    cultivation = get_cultivation(
        db,
        harvest.cultivation_id,
    )

    data = payload.model_dump(exclude_unset=True)

    final_values = {
        "harvested_quantity": data.get(
            "harvested_quantity",
            harvest.harvested_quantity,
        ),
        "marketable_quantity": data.get(
            "marketable_quantity",
            harvest.marketable_quantity,
        ),
        "damaged_quantity": data.get(
            "damaged_quantity",
            harvest.damaged_quantity,
        ),
        "rejected_quantity": data.get(
            "rejected_quantity",
            harvest.rejected_quantity,
        ),
    }

    validate_quantities(
        **final_values
    )

    new_unit = data.get("unit", harvest.unit)

    cultivation_unit = (
        getattr(cultivation, "yield_unit", None) or "KG"
    ).upper()

    if new_unit != cultivation_unit:
        raise HTTPException(
            status_code=400,
            detail=f"Harvest unit must match cultivation yield unit: {cultivation_unit}",
        )

    new_harvest_date = data.get(
        "harvest_date",
        harvest.harvest_date,
    )

    if new_harvest_date < cultivation.start_date:
        raise HTTPException(
            status_code=400,
            detail="Harvest date cannot be before cultivation start date",
        )

    for field, value in data.items():
        setattr(harvest, field, value)

    harvest.status = "DRAFT"
    harvest.rejection_reason = None

    try:
        db.commit()
        db.refresh(harvest)

        return harvest

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Failed to update harvest record",
        )


# ---------------------------------------------------------
# SUBMIT HARVEST
# ---------------------------------------------------------

@router.patch(
    "/{harvest_id}/submit",
    response_model=HarvestResponse,
    dependencies=[
        Depends(require_roles(*AGRICULTURE_ROLES))
    ],
)
def submit_harvest(
    harvest_id: int,
    db: Session = Depends(get_db),
):

    harvest = get_harvest(db, harvest_id)

    if harvest.status not in ("DRAFT", "REJECTED"):
        raise HTTPException(
            status_code=400,
            detail="Only draft or rejected harvest can be submitted",
        )

    get_cultivation(
        db,
        harvest.cultivation_id,
    )

    harvest.status = "SUBMITTED"
    harvest.rejection_reason = None

    try:
        db.commit()
        db.refresh(harvest)

        return harvest

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Failed to submit harvest",
        )


# ---------------------------------------------------------
# APPROVE / REJECT / CANCEL
# ---------------------------------------------------------

@router.patch(
    "/{harvest_id}/status",
    response_model=HarvestResponse,
    dependencies=[
        Depends(require_roles(*AGRICULTURE_ROLES))
    ],
)
def update_harvest_status(
    harvest_id: int,
    payload: HarvestStatusUpdate,
    db: Session = Depends(get_db),
):

    harvest = get_harvest(db, harvest_id)

    allowed_transitions = {
        "DRAFT": {"CANCELLED"},
        "SUBMITTED": {"APPROVED", "REJECTED", "CANCELLED"},
        "REJECTED": {"SUBMITTED", "CANCELLED"},
        "APPROVED": {"CANCELLED"},
        "CANCELLED": set(),
    }

    if payload.status not in allowed_transitions.get(
        harvest.status,
        set(),
    ):
        raise HTTPException(
            status_code=400,
            detail=(
                f"Cannot change harvest status "
                f"from {harvest.status} to {payload.status}"
            ),
        )

    if payload.status == "APPROVED":
        get_cultivation(
            db,
            harvest.cultivation_id,
        )

        harvest.approved_at = datetime.utcnow()
        harvest.rejection_reason = None

    elif payload.status == "REJECTED":
        harvest.rejection_reason = payload.rejection_reason.strip()

    else:
        harvest.rejection_reason = None

    harvest.status = payload.status

    try:
        db.commit()
        db.refresh(harvest)

        return harvest

    except Exception:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail="Failed to update harvest status",
        )
