
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.agriculture.farmer import AgricultureFarmer
from app.models.agriculture.land_detail import AgricultureLandDetail

from app.schemas.agriculture.land_detail import (
    LandCreate,
    LandUpdate,
    LandResponse,
    LandVerification,
)

router = APIRouter(
    prefix="/agriculture/land",
    tags=["Agriculture - Land Details"],
)

AGRICULTURE_ROLES = (
    "CEO",
    "GM",
    "STATE_MANAGER",
    "STATE_COORDINATOR",
    "DISTRICT_MANAGER",
    "DISTRICT_ACCOUNTANT",
    "FIELD_OFFICER",
    "BRANCH_MANAGER",
    "BRANCH_ACCOUNTANT",
)

VERIFICATION_ROLES = (
    "CEO",
    "GM",
    "DISTRICT_MANAGER",
    "BRANCH_MANAGER",
)


def get_land_or_404(db: Session, land_id: int):
    land = db.get(AgricultureLandDetail, land_id)

    if not land:
        raise HTTPException(404, "Land record not found")

    return land


def validate_land_data(data):
    if data.ownership_type:
        data.ownership_type = data.ownership_type.upper()

        if data.ownership_type not in ("OWNED", "LEASED"):
            raise HTTPException(400, "Invalid ownership type")

    if data.ownership_type == "LEASED":
        if not data.lease_start_date or not data.lease_end_date:
            raise HTTPException(
                400,
                "Lease start date and end date are required",
            )

        if data.lease_end_date < data.lease_start_date:
            raise HTTPException(
                400,
                "Lease end date cannot be before start date",
            )

    if (
        data.total_area is not None
        and data.cultivable_area is not None
        and data.cultivable_area > data.total_area
    ):
        raise HTTPException(
            400,
            "Cultivable area cannot exceed total area",
        )


@router.post(
    "",
    response_model=LandResponse,
    status_code=201,
)
def create_land(
    data: LandCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    farmer = db.get(AgricultureFarmer, data.farmer_id)

    if not farmer:
        raise HTTPException(404, "Farmer not found")

    if farmer.status != "ACTIVE":
        raise HTTPException(400, "Cannot add land to inactive farmer")

    validate_land_data(data)

    if data.ownership_type == "LEASED":
        if data.lease_end_date < datetime.utcnow().date():
            raise HTTPException(400, "Lease has already expired")

    if data.ownership_type == "OWNED" and (
        data.lease_start_date or data.lease_end_date
    ):
        raise HTTPException(
            400,
            "Lease dates should not be provided for owned land",
        )

    if data.area_unit.upper() not in (
        "ACRE", "HECTARE", "CENT", "SQUARE_METER"
    ):
        raise HTTPException(400, "Invalid area unit")

    land = AgricultureLandDetail(
        farmer_id=farmer.id,
        branch_office_id=farmer.branch_office_id,
        survey_number=data.survey_number.strip(),
        sub_division_number=data.sub_division_number.strip(),
        village=data.village,
        taluk=data.taluk,
        district=data.district,
        panchayat=data.panchayat,
        state=data.state,
        pincode=data.pincode,
        ownership_type=data.ownership_type,
        owner_name=data.owner_name,
        lease_start_date=data.lease_start_date,
        lease_end_date=data.lease_end_date,
        total_area=data.total_area,
        cultivable_area=data.cultivable_area,
        area_unit=data.area_unit.upper(),
        land_type=data.land_type,
        soil_type=data.soil_type,
        irrigation_type=data.irrigation_type,
        water_source=data.water_source,
        has_electricity=data.has_electricity,
        land_document_key=data.land_document_key,
        remarks=data.remarks,
        verification_status="PENDING",
        created_by=current_user.id,
    )

    try:
        db.add(land)
        db.commit()
        db.refresh(land)
        return land

    except Exception:
        db.rollback()
        raise


@router.get("", response_model=list[LandResponse])
def list_land(
    farmer_id: int | None = Query(default=None, gt=0),
    branch_office_id: int | None = Query(default=None, gt=0),
    verification_status: str | None = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    query = db.query(AgricultureLandDetail).filter(
        AgricultureLandDetail.is_active.is_(True)
    )

    if farmer_id:
        query = query.filter(
            AgricultureLandDetail.farmer_id == farmer_id
        )

    if branch_office_id:
        query = query.filter(
            AgricultureLandDetail.branch_office_id == branch_office_id
        )

    if verification_status:
        query = query.filter(
            AgricultureLandDetail.verification_status
            == verification_status.upper()
        )

    return (
        query.order_by(AgricultureLandDetail.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{land_id}", response_model=LandResponse)
def get_land(
    land_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    return get_land_or_404(db, land_id)


@router.put("/{land_id}", response_model=LandResponse)
def update_land(
    land_id: int,
    data: LandUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    land = get_land_or_404(db, land_id)

    if not land.is_active:
        raise HTTPException(400, "Inactive land cannot be updated")

    if land.verification_status == "VERIFIED":
        raise HTTPException(
            400,
            "Verified land cannot be edited. Contact an authorized officer.",
        )

    update_data = data.model_dump(exclude_unset=True)

    merged = {
        "ownership_type": land.ownership_type,
        "lease_start_date": land.lease_start_date,
        "lease_end_date": land.lease_end_date,
        "total_area": land.total_area,
        "cultivable_area": land.cultivable_area,
        "area_unit": land.area_unit,
    }

    merged.update(update_data)

    if merged["ownership_type"]:
        merged["ownership_type"] = merged["ownership_type"].upper()

    if merged["ownership_type"] not in ("OWNED", "LEASED"):
        raise HTTPException(400, "Invalid ownership type")

    if merged["ownership_type"] == "LEASED":
        if not merged["lease_start_date"] or not merged["lease_end_date"]:
            raise HTTPException(400, "Lease dates are required")

        if merged["lease_end_date"] < merged["lease_start_date"]:
            raise HTTPException(400, "Invalid lease dates")

    else:
        merged["lease_start_date"] = None
        merged["lease_end_date"] = None

    if merged["cultivable_area"] > merged["total_area"]:
        raise HTTPException(
            400,
            "Cultivable area cannot exceed total area",
        )

    if merged["area_unit"]:
        merged["area_unit"] = merged["area_unit"].upper()

    if merged["area_unit"] not in (
        "ACRE", "HECTARE", "CENT", "SQUARE_METER"
    ):
        raise HTTPException(400, "Invalid area unit")

    update_data["ownership_type"] = merged["ownership_type"]
    update_data["lease_start_date"] = merged["lease_start_date"]
    update_data["lease_end_date"] = merged["lease_end_date"]
    update_data["area_unit"] = merged["area_unit"]

    for key, value in update_data.items():
        setattr(land, key, value)

    # Changes to land details require fresh verification.
    land.verification_status = "PENDING"
    land.verified_by = None
    land.verified_at = None
    land.verification_remarks = None

    land.updated_by = current_user.id

    try:
        db.commit()
        db.refresh(land)
        return land

    except Exception:
        db.rollback()
        raise


@router.patch("/{land_id}/verify", response_model=LandResponse)
def verify_land(
    land_id: int,
    data: LandVerification,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*VERIFICATION_ROLES)),
):
    land = get_land_or_404(db, land_id)

    if not land.is_active:
        raise HTTPException(400, "Inactive land cannot be verified")

    verification_status = data.verification_status.upper()

    if verification_status not in ("VERIFIED", "REJECTED"):
        raise HTTPException(
            400,
            "Verification status must be VERIFIED or REJECTED",
        )

    land.verification_status = verification_status
    land.verification_remarks = data.verification_remarks
    land.verified_by = current_user.id
    land.verified_at = datetime.utcnow()

    try:
        db.commit()
        db.refresh(land)
        return land

    except Exception:
        db.rollback()
        raise


@router.delete("/{land_id}")
def deactivate_land(
    land_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    land = get_land_or_404(db, land_id)

    land.is_active = False
    land.updated_by = current_user.id

    db.commit()

    return {
        "message": "Land deactivated successfully",
        "land_id": land.id,
    }
