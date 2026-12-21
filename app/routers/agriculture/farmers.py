
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles

from app.models.agriculture.farmer import AgricultureFarmer
from app.models.agriculture.land_detail import AgricultureLandDetail
from app.models.member_application import MemberApplication

from app.schemas.agriculture.farmer import (
    FarmerCreate,
    FarmerUpdate,
    FarmerResponse,
)

router = APIRouter(
    prefix="/agriculture/farmers",
    tags=["Agriculture - Farmers"],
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


def get_farmer_or_404(db: Session, farmer_id: int):
    farmer = db.get(AgricultureFarmer, farmer_id)

    if not farmer:
        raise HTTPException(404, "Farmer not found")

    return farmer


@router.post(
    "",
    response_model=FarmerResponse,
    status_code=201,
)
def create_farmer(
    data: FarmerCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    member = db.get(MemberApplication, data.member_application_id)

    if not member:
        raise HTTPException(404, "Member application not found")

    if (
        member.application_status != "approved"
        or not member.member_code
    ):
        raise HTTPException(
            400,
            "Only approved members can register as farmers",
        )

    existing = (
        db.query(AgricultureFarmer)
        .filter(
            AgricultureFarmer.member_application_id == member.id
        )
        .first()
    )

    if existing:
        raise HTTPException(
            409,
            "This member is already registered as a farmer",
        )

    farming_type = data.farming_type.upper()

    if farming_type not in ("OWNER", "TENANT", "BOTH"):
        raise HTTPException(400, "Invalid farming type")

    farmer = AgricultureFarmer(
        member_application_id=member.id,
        branch_office_id=member.branch_office_id,
        farming_type=farming_type,
        occupation=data.occupation,
        agricultural_experience_years=data.agricultural_experience_years,
        village=data.village,
        panchayat=data.panchayat,
        taluk=data.taluk,
        district=data.district,
        state=data.state,
        pincode=data.pincode,
        alternative_phone=data.alternative_phone,
        remarks=data.remarks,
        created_by=current_user.id,
    )

    try:
        db.add(farmer)
        db.commit()
        db.refresh(farmer)
        return farmer

    except Exception:
        db.rollback()
        raise


@router.get("", response_model=list[FarmerResponse])
def list_farmers(
    search: str | None = Query(default=None),
    status: str | None = Query(default="ACTIVE"),
    branch_office_id: int | None = Query(default=None, gt=0),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    query = db.query(AgricultureFarmer)

    if status:
        query = query.filter(
            AgricultureFarmer.status == status.upper()
        )

    if branch_office_id:
        query = query.filter(
            AgricultureFarmer.branch_office_id == branch_office_id
        )

    if search:
        search_value = f"%{search.strip()}%"

        query = (
            query.join(
                MemberApplication,
                AgricultureFarmer.member_application_id
                == MemberApplication.id,
            )
            .filter(
                or_(
                    AgricultureFarmer.farmer_code.ilike(search_value),
                    MemberApplication.member_code.ilike(search_value),
                    MemberApplication.full_name.ilike(search_value),
                    MemberApplication.phone.ilike(search_value),
                )
            )
        )

    return (
        query.order_by(AgricultureFarmer.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/{farmer_id}", response_model=FarmerResponse)
def get_farmer(
    farmer_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    farmer = get_farmer_or_404(db, farmer_id)

    return farmer


@router.put("/{farmer_id}", response_model=FarmerResponse)
def update_farmer(
    farmer_id: int,
    data: FarmerUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    farmer = get_farmer_or_404(db, farmer_id)

    if farmer.status != "ACTIVE":
        raise HTTPException(400, "Inactive farmer cannot be updated")

    update_data = data.model_dump(exclude_unset=True)

    if "farming_type" in update_data:
        farming_type = update_data["farming_type"]

        if farming_type is None or farming_type.upper() not in (
            "OWNER", "TENANT", "BOTH"
        ):
            raise HTTPException(400, "Invalid farming type")

        update_data["farming_type"] = farming_type.upper()

    for key, value in update_data.items():
        setattr(farmer, key, value)

    farmer.updated_by = current_user.id

    try:
        db.commit()
        db.refresh(farmer)
        return farmer

    except Exception:
        db.rollback()
        raise


@router.delete("/{farmer_id}")
def deactivate_farmer(
    farmer_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    farmer = get_farmer_or_404(db, farmer_id)

    farmer.status = "INACTIVE"
    farmer.updated_by = current_user.id

    db.commit()

    return {
        "message": "Farmer deactivated successfully",
        "farmer_code": farmer.farmer_code,
    }


@router.get("/{farmer_id}/land")
def get_farmer_land(
    farmer_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    farmer = get_farmer_or_404(db, farmer_id)

    lands = (
        db.query(AgricultureLandDetail)
        .filter(
            AgricultureLandDetail.farmer_id == farmer.id,
            AgricultureLandDetail.is_active.is_(True),
        )
        .order_by(AgricultureLandDetail.id.desc())
        .all()
    )

    from app.schemas.agriculture.land_detail import LandResponse

    return [
        LandResponse.model_validate(land)
        for land in lands
    ]
