
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from decimal import Decimal
from secrets import token_hex

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.share import Share
from app.models.share_setting import ShareSetting
from app.models.user import User
from app.schemas.share import (
    ShareCreate,
    ShareUpdate,
    ShareResponse
)


router = APIRouter(
    prefix="/shares",
    tags=["Shares"]
)


# -----------------------------------------
# GET ACTIVE SHARE AMOUNT
# -----------------------------------------
def get_active_share_setting(db: Session):

    setting = (
        db.query(ShareSetting)
        .filter(ShareSetting.is_active == True)
        .first()
    )

    if not setting:
        raise HTTPException(
            status_code=400,
            detail="Active share setting not found"
        )

    return setting


# -----------------------------------------
# CREATE / SUBMIT SHARE
# -----------------------------------------
@router.post("/", response_model=ShareResponse)
def submit_share(
    data: ShareCreate,
    current_user: User = Depends(require_roles()),
    db: Session = Depends(get_db)
):

    if data.payment_method not in ["ONLINE", "CASH"]:
        raise HTTPException(
            status_code=400,
            detail="Invalid payment method"
        )

    setting = get_active_share_setting(db)

    share_amount = Decimal(str(setting.share_amount))

    total_amount = share_amount * data.number_of_shares

    share = Share(
        user_id=current_user.id,
        submitted_by=current_user.id,
        share_number=f"SHR-{token_hex(6).upper()}",
        number_of_shares=data.number_of_shares,
        share_amount=share_amount,
        total_amount=total_amount,
        payment_method=data.payment_method,
        referral_code=data.referral_code,
        status="PENDING"
    )

    db.add(share)
    db.commit()
    db.refresh(share)

    return share


# -----------------------------------------
# GET MY SHARES
# -----------------------------------------
@router.get("/", response_model=list[ShareResponse])
def get_my_shares(
    current_user: User = Depends(require_roles()),
    db: Session = Depends(get_db)
):

    return (
        db.query(Share)
        .filter(Share.user_id == current_user.id)
        .order_by(Share.id.desc())
        .all()
    )


# -----------------------------------------
# GET SINGLE SHARE
# -----------------------------------------
@router.get("/{share_id}", response_model=ShareResponse)
def get_share(
    share_id: int,
    current_user: User = Depends(require_roles()),
    db: Session = Depends(get_db)
):

    share = (
        db.query(Share)
        .filter(
            Share.id == share_id,
            Share.user_id == current_user.id
        )
        .first()
    )

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found"
        )

    return share


# -----------------------------------------
# UPDATE PENDING SHARE
# -----------------------------------------
@router.put("/{share_id}", response_model=ShareResponse)
def update_share(
    share_id: int,
    data: ShareUpdate,
    current_user: User = Depends(require_roles()),
    db: Session = Depends(get_db)
):

    share = (
        db.query(Share)
        .filter(
            Share.id == share_id,
            Share.user_id == current_user.id
        )
        .first()
    )

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found"
        )

    if share.status != "PENDING":
        raise HTTPException(
            status_code=400,
            detail="Only pending shares can be updated"
        )

    if data.payment_method is not None:

        if data.payment_method not in ["ONLINE", "CASH"]:
            raise HTTPException(
                status_code=400,
                detail="Invalid payment method"
            )

        share.payment_method = data.payment_method

    if data.number_of_shares is not None:

        setting = get_active_share_setting(db)

        share.number_of_shares = data.number_of_shares

        share.share_amount = Decimal(
            str(setting.share_amount)
        )

        share.total_amount = (
            share.share_amount * share.number_of_shares
        )

    if data.referral_code is not None:
        share.referral_code = data.referral_code

    db.commit()
    db.refresh(share)

    return share


# -----------------------------------------
# DELETE PENDING SHARE
# -----------------------------------------
@router.delete("/{share_id}")
def delete_share(
    share_id: int,
    current_user: User = Depends(require_roles()),
    db: Session = Depends(get_db)
):

    share = (
        db.query(Share)
        .filter(
            Share.id == share_id,
            Share.user_id == current_user.id
        )
        .first()
    )

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found"
        )

    if share.status != "PENDING":
        raise HTTPException(
            status_code=400,
            detail="Only pending shares can be deleted"
        )

    db.delete(share)
    db.commit()

    return {
        "message": "Share deleted successfully"
    }
