from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, func
from sqlalchemy.exc import IntegrityError

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.core.field_encryption import encrypt_field

from app.models.agriculture.farmer import AgricultureFarmer
from app.models.member_application import MemberApplication
from app.models.user import User

from app.schemas.agriculture.farmer import (
    FarmerCreate,
    FarmerUpdate,
    FarmerResponse,
    validate_bank_details,
)


router = APIRouter(
    prefix="/agriculture/farmers",
    tags=["Agriculture - Farmers"],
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


BANK_TEXT_FIELDS = {
    "bank_account_holder_name",
    "bank_name",
    "bank_branch",
    "bank_ifsc_code",
    "bank_account_type",
}


FARMER_UPDATE_FIELDS = {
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


def get_farmer_or_404(db: Session, farmer_id: int):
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


def validate_existing_bank_details(farmer: AgricultureFarmer):
    """
    Validate the combined bank details after an update.

    The actual account number is never decrypted for validation.
    Its encrypted value is sufficient to establish that it exists.
    """

    values = {
        "bank_account_holder_name": farmer.bank_account_holder_name,
        "bank_name": farmer.bank_name,
        "bank_branch": farmer.bank_branch,
        "bank_account_number": (
            "ACCOUNT_EXISTS"
            if farmer.bank_account_number_encrypted
            else None
        ),
        "bank_ifsc_code": farmer.bank_ifsc_code,
        "bank_account_type": farmer.bank_account_type,
    }

    try:
        validate_bank_details(values)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        )


# ---------------------------------------------------------
# 1. GET ELIGIBLE MEMBERS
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
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    query = (
        db.query(MemberApplication)
        .outerjoin(
            AgricultureFarmer,
            AgricultureFarmer.member_application_id
            == MemberApplication.id,
        )
        .filter(
            func.lower(MemberApplication.application_status)
            == "approved",
            MemberApplication.member_code.isnot(None),
            func.trim(MemberApplication.member_code) != "",
            AgricultureFarmer.id.is_(None),
        )
    )

    if branch_office_id is not None:
        query = query.filter(
            MemberApplication.branch_office_id == branch_office_id
        )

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

@router.post(
    "/",
    response_model=FarmerResponse,
    status_code=201,
)
def create_farmer(
    data: FarmerCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    member = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.id == data.member_application_id
        )
        .first()
    )

    if not member:
        raise HTTPException(
            status_code=404,
            detail="Member application not found",
        )

    if (member.application_status or "").lower() != "approved":
        raise HTTPException(
            status_code=400,
            detail="Only approved members can be registered as farmers",
        )

    if not member.member_code or not member.member_code.strip():
        raise HTTPException(
            status_code=400,
            detail="Member code is not available",
        )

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

    payload = data.model_dump(
        exclude={
            "member_application_id",
            "bank_account_number",
        }
    )

    account_number = data.bank_account_number

    if account_number:
        payload["bank_account_number_encrypted"] = (
            encrypt_field(account_number)
        )
        payload["bank_account_number_last4"] = account_number[-4:]
    else:
        payload["bank_account_number_encrypted"] = None
        payload["bank_account_number_last4"] = None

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

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=409,
            detail="Farmer registration conflicts with an existing record",
        )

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

@router.get(
    "/",
    response_model=list[FarmerResponse],
)
def list_farmers(
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    branch_office_id: Optional[int] = Query(None, gt=0),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    query = (
        db.query(AgricultureFarmer)
        .join(
            MemberApplication,
            AgricultureFarmer.member_application_id
            == MemberApplication.id,
        )
    )

    if status:
        query = query.filter(
            func.lower(AgricultureFarmer.status)
            == status.strip().lower()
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

@router.get(
    "/{farmer_id}",
    response_model=FarmerResponse,
)
def get_farmer(
    farmer_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    return get_farmer_or_404(db, farmer_id)


# ---------------------------------------------------------
# 5. UPDATE FARMER
# ---------------------------------------------------------

@router.put(
    "/{farmer_id}",
    response_model=FarmerResponse,
)
def update_farmer(
    farmer_id: int,
    data: FarmerUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    farmer = get_farmer_or_404(db, farmer_id)

    update_data = data.model_dump(exclude_unset=True)

    # Update ordinary farmer fields.
    for field, value in update_data.items():
        if field in FARMER_UPDATE_FIELDS:
            setattr(farmer, field, value)

    # Update bank text fields.
    for field in BANK_TEXT_FIELDS:
        if field in update_data:
            setattr(farmer, field, update_data[field])

    # Update or clear the account number.
    if "bank_account_number" in update_data:
        account_number = update_data["bank_account_number"]

        if account_number:
            farmer.bank_account_number_encrypted = (
                encrypt_field(account_number)
            )
            farmer.bank_account_number_last4 = account_number[-4:]

        else:
            farmer.bank_account_number_encrypted = None
            farmer.bank_account_number_last4 = None

    # Validate the combined bank details.
    validate_existing_bank_details(farmer)

    farmer.updated_by = current_user.id

    try:
        db.commit()
        db.refresh(farmer)

    except IntegrityError:
        db.rollback()

        raise HTTPException(
            status_code=400,
            detail="Invalid farmer update",
        )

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
    current_user: User = Depends(
        require_roles(*AGRICULTURE_ROLES)
    ),
):
    farmer = get_farmer_or_404(db, farmer_id)

    farmer.status = "INACTIVE"
    farmer.updated_by = current_user.id

    db.commit()

    return {
        "message": "Farmer deactivated successfully",
        "farmer_id": farmer.id,
    }