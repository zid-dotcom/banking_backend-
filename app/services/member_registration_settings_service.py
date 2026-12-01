import logging
from decimal import Decimal

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.models.member_registration_settings import MemberRegistrationSettings
from app.models.user import User
from app.schemas.member_registration_settings import MemberRegistrationSettingsOut
from app.services.object_storage_service import upload_image

logger = logging.getLogger(__name__)

async def _upload_qr_image(file: UploadFile) -> str:
    _, public_url = await upload_image(
        file,
        "member-registration/qr",
        is_public=True,
    )
    if not public_url:
        logger.error("Public QR image upload did not return a public URL")
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Could not create public URL for QR image",
        )
    return public_url


def _to_out(settings: MemberRegistrationSettings) -> MemberRegistrationSettingsOut:
    return MemberRegistrationSettingsOut(
        membership_fee=settings.membership_fee,
        qr_image_url=settings.qr_image_url,
    )


def get_member_registration_settings(db: Session) -> MemberRegistrationSettingsOut:
    settings = db.get(MemberRegistrationSettings, 1)
    if not settings:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Member registration settings have not been configured",
        )
    return _to_out(settings)


async def update_member_registration_settings(
    db: Session,
    membership_fee: Decimal,
    qr_image: UploadFile | None,
    updated_by: User,
) -> MemberRegistrationSettingsOut:
    settings = db.get(MemberRegistrationSettings, 1)
    uploaded_url = await _upload_qr_image(qr_image) if qr_image is not None else None
    if settings is None and uploaded_url is None:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Upload a QR image when creating registration settings",
        )

    if settings is None:
        settings = MemberRegistrationSettings(
            id=1,
            membership_fee=membership_fee,
            qr_image_url=uploaded_url,
            updated_by=updated_by.id,
        )
        db.add(settings)
    else:
        settings.membership_fee = membership_fee
        if uploaded_url is not None:
            settings.qr_image_url = uploaded_url
        settings.updated_by = updated_by.id

    db.commit()
    db.refresh(settings)
    return _to_out(settings)
