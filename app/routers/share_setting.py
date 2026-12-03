
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.share_setting import ShareSetting
from app.schemas.share_setting import (
    ShareSettingCreate,
    ShareSettingUpdate,
    ShareSettingResponse,
)

# Replace this import with the actual admin dependency
# used in your banking project.
from app.core.dependencies import require_roles
from app.models.user import User


router = APIRouter(
    prefix="/admin/share-settings",
    tags=["Super Admin Share Settings APIs"]
)


# -----------------------------------
# CREATE SHARE SETTING
# -----------------------------------
@router.post(
    "/",
    response_model=ShareSettingResponse,
    status_code=status.HTTP_201_CREATED
)
def create_share_setting(
    data: ShareSettingCreate,
    user: User = Depends(require_roles()),
    db: Session = Depends(get_db)
):
    # Deactivate previous active settings
    db.query(ShareSetting).filter(
        ShareSetting.is_active == True
    ).update(
        {"is_active": False},
        synchronize_session=False
    )

    setting = ShareSetting(
        share_amount=data.share_amount,
        is_active=True
    )

    db.add(setting)
    db.commit()
    db.refresh(setting)

    return setting


# -----------------------------------
# GET ALL SHARE SETTINGS
# -----------------------------------
@router.get(
    "/",
    response_model=list[ShareSettingResponse]
)
def get_share_settings(
    user: User = Depends(require_roles()),
    db: Session = Depends(get_db)
):
    return (
        db.query(ShareSetting)
        .order_by(ShareSetting.id.desc())
        .all()
    )


# -----------------------------------
# GET ACTIVE SHARE SETTING
# -----------------------------------
@router.get(
    "/active",
    response_model=ShareSettingResponse
)
def get_active_share_setting(
    db: Session = Depends(get_db)
):
    setting = (
        db.query(ShareSetting)
        .filter(ShareSetting.is_active == True)
        .order_by(ShareSetting.id.desc())
        .first()
    )

    if not setting:
        raise HTTPException(
            status_code=404,
            detail="Active share setting not found"
        )

    return setting


# -----------------------------------
# GET SHARE SETTING BY ID
# -----------------------------------
@router.get(
    "/{setting_id}",
    response_model=ShareSettingResponse
)
def get_share_setting(
    setting_id: int,
    user: User = Depends(require_roles()),
    db: Session = Depends(get_db)
):
    setting = db.query(ShareSetting).filter(
        ShareSetting.id == setting_id
    ).first()

    if not setting:
        raise HTTPException(
            status_code=404,
            detail="Share setting not found"
        )

    return setting


# -----------------------------------
# UPDATE SHARE SETTING
# -----------------------------------
@router.put(
    "/{setting_id}",
    response_model=ShareSettingResponse
)
def update_share_setting(
    setting_id: int,
    data: ShareSettingUpdate,
    user: User = Depends(require_roles()),
    db: Session = Depends(get_db)
):
    setting = db.query(ShareSetting).filter(
        ShareSetting.id == setting_id
    ).first()

    if not setting:
        raise HTTPException(
            status_code=404,
            detail="Share setting not found"
        )

    if setting.is_active:
        setting.share_amount = data.share_amount
    else:
        raise HTTPException(
            status_code=400,
            detail="Cannot update an inactive share setting"
        )

    db.commit()
    db.refresh(setting)

    return setting


# -----------------------------------
# DELETE SHARE SETTING
# -----------------------------------
@router.delete("/{setting_id}")
def delete_share_setting(
    setting_id: int,
    user: User = Depends(require_roles()),
    db: Session = Depends(get_db)
):
    setting = db.query(ShareSetting).filter(
        ShareSetting.id == setting_id
    ).first()

    if not setting:
        raise HTTPException(
            status_code=404,
            detail="Share setting not found"
        )

    # Soft delete: deactivate instead of removing history
    setting.is_active = False

    db.commit()

    return {
        "message": "Share setting deactivated successfully"
    }
