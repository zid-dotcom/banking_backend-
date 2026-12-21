
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, func

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.agriculture.farmer import AgricultureFarmer
from app.models.member_application import MemberApplication
from app.models.user import User

from app.schemas.agriculture.farmer import (
    FarmerCreate,
    FarmerUpdate,
    FarmerResponse,
)


router = APIRouter(
    prefix="/agriculture/farmers",
    tags=["Agriculture - Farmers"],
)


# Roles allowed to access farmer APIs.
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
# 1. GET ELIGIBLE MEMBERS
# IMPORTANT: Keep this endpoint ABOVE /{farmer_id}
# ---------------------------------------------------------

@router.get("/eligible-members")
def get_eligible_members(
    search: Optional[str] = Query(
        None,
        description="Search by member code, member name or phone number",
    ),
    branch_office_id: Optional[int] = Query(
        None,
        gt=0,
        description="Filter by branch office ID",
    ),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*AGRICULTURE_ROLES)),
):
    """
    Return approved members who:
    1. Have an approved membership application.
    2. Have a member_code.
    3. Are not already registered as agriculture farmers.

    The returned member_application_id is used when creating a farmer.
    """

    query = (
        db.query(MemberApplication)
        .outerjoin(
            AgricultureFarmer,
            AgricultureFarmer.member_application_id == MemberApplication.id,
        )
        .filter(
            func.lower(MemberApplication.application_status) == "approved",
            MemberApplication.member_code.isnot(None),
            func.trim(MemberApplication.member_code) != "",
            AgricultureFarmer.id.is_(None),
        )
    )

    # Optional branch filter.
    if branch_office_id is not None:
        query = query.filter(
            MemberApplication.branch_office_id == branch_office_id
        )

    # Search by member code, name or phone.
    if search:
        search_value = f"%{search.strip()}%"

        query = query.filter(
            or_(
                MemberApplication.member_code.ilike(search_value),
                MemberApplication.full_name.ilike(search_value),
                MemberApplication.phone.ilike(search_value),
            )
        )

    total = query.count()

    members = (
        query
        .order_by(MemberApplication.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "members": [
            {
                "member_application_id": member.id,
                "member_code": member.member_code,
                "full_name": member.full_name,
                "phone": member.phone,
                "address": member.address,
                "branch_office_id": member.branch_office_id,
            }
            for member in members
        ],
    }


# ---------------------------------------------------------
# 2. CREATE FARMER
# ---------------------------------------------------------

@router.post("/", response_model=FarmerResponse, status_code=201)
def create_farmer(
    data: FarmerCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*AGRICULTURE_ROLES)),
):
    # Find the member application.
    member = (
        db.query(MemberApplication)
        .filter(MemberApplication.id == data.member_application_id)
        .first()
    )

    if not member:
        raise HTTPException(
            status_code=404,
            detail="Member application not found",
        )

    # Only approved members can be registered as farmers.
    if (member.application_status or "").lower() != "approved":
        raise HTTPException(
            status_code=400,
            detail="Only approved members can be registered as farmers",
        )

    if not member.member_code:
        raise HTTPException(
            status_code=400,
            detail="Member code is not available",
        )

    # Check whether this member is already registered.
    existing_farmer = (
        db.query(AgricultureFarmer)
        .filter(
            AgricultureFarmer.member_application_id == member.id
        )
        .first()
    )

    if existing_farmer:
        raise HTTPException(
            status_code=409,
            detail="This member is already registered as a farmer",
        )

    payload = data.model_dump(exclude={"member_application_id"})

    farmer = AgricultureFarmer(
        member_application_id=member.id,
        branch_office_id=member.branch_office_id,
        created_by=current_user.id,
        **payload,
    )

    db.add(farmer)

    try:
        db.commit()
        db.refresh(farmer)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to register farmer",
        )

    return farmer


# ---------------------------------------------------------
# 3. LIST FARMERS
# ---------------------------------------------------------

@router.get("/", response_model=list[FarmerResponse])
def list_farmers(
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    branch_office_id: Optional[int] = Query(None, gt=0),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*AGRICULTURE_ROLES)),
):
    query = (
        db.query(AgricultureFarmer)
        .join(
            MemberApplication,
            AgricultureFarmer.member_application_id == MemberApplication.id,
        )
    )

    if status:
        query = query.filter(
            func.lower(AgricultureFarmer.status) == status.lower()
        )

    if branch_office_id is not None:
        query = query.filter(
            AgricultureFarmer.branch_office_id == branch_office_id
        )

    if search:
        search_value = f"%{search.strip()}%"

        query = query.filter(
            or_(
                AgricultureFarmer.farmer_code.ilike(search_value),
                MemberApplication.member_code.ilike(search_value),
                MemberApplication.full_name.ilike(search_value),
                MemberApplication.phone.ilike(search_value),
            )
        )

    return (
        query
        .order_by(AgricultureFarmer.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


# ---------------------------------------------------------
# 4. GET FARMER BY ID
# ---------------------------------------------------------

@router.get("/{farmer_id}", response_model=FarmerResponse)
def get_farmer(
    farmer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*AGRICULTURE_ROLES)),
):
    farmer = (
        db.query(AgricultureFarmer)
        .filter(AgricultureFarmer.id == farmer_id)
        .first()
    )

    if not farmer:
        raise HTTPException(
            status_code=404,
            detail="Farmer not found",
        )

    return farmer


# ---------------------------------------------------------
# 5. UPDATE FARMER
# ---------------------------------------------------------

@router.put("/{farmer_id}", response_model=FarmerResponse)
def update_farmer(
    farmer_id: int,
    data: FarmerUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*AGRICULTURE_ROLES)),
):
    farmer = (
        db.query(AgricultureFarmer)
        .filter(AgricultureFarmer.id == farmer_id)
        .first()
    )

    if not farmer:
        raise HTTPException(
            status_code=404,
            detail="Farmer not found",
        )

    update_data = data.model_dump(exclude_unset=True)

    # Do not allow changing the member or branch through this endpoint.
    allowed_fields = {
        "farming_type",
        "occupation",
        "agricultural_experience_years",
        "village",
        "panchayat",
        "taluk",
        "district",
        "state",
        "pincode",
        "alternative_phone",
        "remarks",
        "status",
    }

    for field, value in update_data.items():
        if field in allowed_fields:
            setattr(farmer, field, value)

    farmer.updated_by = current_user.id

    try:
        db.commit()
        db.refresh(farmer)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update farmer",
        )

    return farmer


# ---------------------------------------------------------
# 6. DEACTIVATE FARMER
# ---------------------------------------------------------

@router.delete("/{farmer_id}")
def deactivate_farmer(
    farmer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*AGRICULTURE_ROLES)),
):
    farmer = (
        db.query(AgricultureFarmer)
        .filter(AgricultureFarmer.id == farmer_id)
        .first()
    )

    if not farmer:
        raise HTTPException(
            status_code=404,
            detail="Farmer not found",
        )

    farmer.status = "INACTIVE"
    farmer.updated_by = current_user.id

    db.commit()

    return {
        "message": "Farmer deactivated successfully",
        "farmer_id": farmer.id,
    }
