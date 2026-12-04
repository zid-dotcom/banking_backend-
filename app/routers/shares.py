from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from decimal import Decimal
from secrets import token_hex

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.share import Share
from app.models.share_setting import ShareSetting
from app.models.user import User
from app.models.member_application import MemberApplication

from app.schemas.share import (
    ShareCreate,
    ShareUpdate,
    ShareResponse,
)


router = APIRouter(
    prefix="/shares",
    tags=["Shares"],
)


# -----------------------------------------
# PERMITTED BANK STAFF ROLES
# SUPER_ADMIN IS ALLOWED AUTOMATICALLY
# BY require_roles()
# -----------------------------------------
SHARE_STAFF_ROLES = (
    "HR_HEAD",
    "FINANCE_HEAD",
    "CEO",
    "GM",
    "CASHIER",
    "BRANCH_ACCOUNTANT",
    "DISTRICT_ACCOUNTANT",
)


# -----------------------------------------
# GET ACTIVE SHARE AMOUNT
# -----------------------------------------
def get_active_share_setting(db: Session):

    setting = (
        db.query(ShareSetting)
        .filter(ShareSetting.is_active.is_(True))
        .first()
    )

    if not setting:
        raise HTTPException(
            status_code=400,
            detail="Active share setting not found",
        )

    return setting


# -----------------------------------------
# GET APPROVED MEMBER
# -----------------------------------------
def get_approved_member(
    member_application_id: int,
    db: Session,
):

    member = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.id == member_application_id,
            func.lower(MemberApplication.application_status) == "approved",
        )
        .first()
    )

    if not member:
        raise HTTPException(
            status_code=404,
            detail="Approved member application not found",
        )

    if not member.member_code:
        raise HTTPException(
            status_code=400,
            detail="Member code is not assigned to this member",
        )

    return member


# -----------------------------------------
# VALIDATE REFERRAL CODE
# Must belong to an approved member
# -----------------------------------------
def validate_referral_code(
    referral_code: str | None,
    db: Session,
    member_application_id: int | None = None,
):

    if referral_code is None:
        return None

    referral_code = referral_code.strip()

    if not referral_code:
        return None

    referrer = (
        db.query(MemberApplication)
        .filter(
            func.upper(func.trim(MemberApplication.referral_code))
            == referral_code.upper(),
            func.lower(MemberApplication.application_status) == "approved",
        )
        .first()
    )

    if not referrer:
        raise HTTPException(
            status_code=400,
            detail="Invalid referral code. No approved member found with this referral code.",
        )

    if (
        member_application_id is not None
        and referrer.id == member_application_id
    ):
        raise HTTPException(
            status_code=400,
            detail="A member cannot use their own referral code.",
        )

    return referrer.referral_code


# -----------------------------------------
# CREATE / SUBMIT SHARE
# All permitted bank staff can submit
# -----------------------------------------
@router.post("/", response_model=ShareResponse)
def submit_share(
    data: ShareCreate,
    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    if data.payment_method not in ["ONLINE", "CASH"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid payment method. Use ONLINE or CASH.",
        )

    # Get approved member
    member = get_approved_member(
        member_application_id=data.member_application_id,
        db=db,
    )

    # Validate referral code
    valid_referral_code = validate_referral_code(
        referral_code=data.referral_code,
        db=db,
        member_application_id=member.id,
    )

    # Get active share amount
    setting = get_active_share_setting(db)

    share_amount = Decimal(str(setting.share_amount))

    total_amount = share_amount * data.number_of_shares

    share = Share(
        member_application_id=member.id,
        member_code=member.member_code,

        share_number=f"SHR-{token_hex(6).upper()}",

        number_of_shares=data.number_of_shares,

        share_amount=share_amount,
        total_amount=total_amount,

        payment_method=data.payment_method,
        referral_code=valid_referral_code,

        status="PENDING",

        # Logged-in bank staff ID
        submitted_by=current_user.id,
    )

    try:
        db.add(share)
        db.commit()
        db.refresh(share)

    except Exception:
        db.rollback()
        raise

    return share


# -----------------------------------------
# GET SHARES SUBMITTED BY CURRENT STAFF
# -----------------------------------------
@router.get("/", response_model=list[ShareResponse])
def get_my_submitted_shares(
    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    return (
        db.query(Share)
        .filter(
            Share.submitted_by == current_user.id
        )
        .order_by(Share.id.desc())
        .all()
    )


# -----------------------------------------
# GET ALL SHARES FOR A MEMBER
# -----------------------------------------
@router.get(
    "/member/{member_application_id}",
    response_model=list[ShareResponse],
)
def get_member_shares(
    member_application_id: int,
    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    member = get_approved_member(
        member_application_id=member_application_id,
        db=db,
    )

    return (
        db.query(Share)
        .filter(
            Share.member_application_id == member.id
        )
        .order_by(Share.id.desc())
        .all()
    )


# -----------------------------------------
# GET SINGLE SHARE
# Only submitting staff can access
# -----------------------------------------
@router.get("/{share_id}", response_model=ShareResponse)
def get_share(
    share_id: int,
    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    share = (
        db.query(Share)
        .filter(
            Share.id == share_id,
            Share.submitted_by == current_user.id,
        )
        .first()
    )

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found",
        )

    return share


# -----------------------------------------
# UPDATE PENDING SHARE
# -----------------------------------------
@router.put("/{share_id}", response_model=ShareResponse)
def update_share(
    share_id: int,
    data: ShareUpdate,
    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    share = (
        db.query(Share)
        .filter(
            Share.id == share_id,
            Share.submitted_by == current_user.id,
        )
        .first()
    )

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found",
        )

    if share.status != "PENDING":
        raise HTTPException(
            status_code=400,
            detail="Only pending shares can be updated",
        )

    # Update payment method
    if data.payment_method is not None:
        if data.payment_method not in ["ONLINE", "CASH"]:
            raise HTTPException(
                status_code=400,
                detail="Invalid payment method. Use ONLINE or CASH.",
            )

        share.payment_method = data.payment_method

    # Update number of shares and amount
    if data.number_of_shares is not None:

        setting = get_active_share_setting(db)

        share.number_of_shares = data.number_of_shares
        share.share_amount = Decimal(str(setting.share_amount))

        share.total_amount = (
            share.share_amount * data.number_of_shares
        )

    # Validate and update referral code
    if data.referral_code is not None:

        valid_referral_code = validate_referral_code(
            referral_code=data.referral_code,
            db=db,
            member_application_id=share.member_application_id,
        )

        share.referral_code = valid_referral_code

    try:
        db.commit()
        db.refresh(share)

    except Exception:
        db.rollback()
        raise

    return share


# -----------------------------------------
# DELETE PENDING SHARE
# -----------------------------------------
@router.delete("/{share_id}")
def delete_share(
    share_id: int,
    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    share = (
        db.query(Share)
        .filter(
            Share.id == share_id,
            Share.submitted_by == current_user.id,
        )
        .first()
    )

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found",
        )

    if share.status != "PENDING":
        raise HTTPException(
            status_code=400,
            detail="Only pending shares can be deleted",
        )

    try:
        db.delete(share)
        db.commit()

    except Exception:
        db.rollback()
        raise

    return {
        "message": "Share deleted successfully",
    }
