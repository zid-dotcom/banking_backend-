import logging
from decimal import Decimal

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.models.member_registration_settings import MemberRegistrationSettings
from app.models.user import User
from app.schemas.member_registration_settings import (
    MemberRegistrationBankDetailsOut,
    MemberRegistrationSettingsOut,
)
from app.services.object_storage_service import upload_image
from app.services.registration_share_service import (
    INITIAL_REGISTRATION_SHARE_COUNT,
    get_active_share_setting,
)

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


def _to_out(
    db: Session,
    settings: MemberRegistrationSettings,
) -> MemberRegistrationSettingsOut:
    share_setting = get_active_share_setting(db)
    initial_share_total = (
        share_setting.share_amount * INITIAL_REGISTRATION_SHARE_COUNT
    )
    return MemberRegistrationSettingsOut(
        membership_fee=settings.membership_fee,
        qr_image_url=settings.qr_image_url,
        account_number=settings.account_number,
        ifsc_code=settings.ifsc_code,
        bank_name=settings.bank_name,
        share_amount=share_setting.share_amount,
        initial_share_count=INITIAL_REGISTRATION_SHARE_COUNT,
        initial_share_total=initial_share_total,
        total_due=settings.membership_fee + initial_share_total,
    )


def get_member_registration_settings(db: Session) -> MemberRegistrationSettingsOut:
    settings = db.get(MemberRegistrationSettings, 1)
    if not settings:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Member registration settings have not been configured",
        )
    return _to_out(db, settings)


def get_member_registration_bank_details(
    db: Session,
) -> MemberRegistrationBankDetailsOut:
    settings = db.get(MemberRegistrationSettings, 1)
    if (
        not settings
        or not settings.account_number
        or not settings.ifsc_code
        or not settings.bank_name
    ):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Super Admin has not configured member-registration bank details",
        )
    return MemberRegistrationBankDetailsOut(
        account_number=settings.account_number,
        ifsc_code=settings.ifsc_code,
        bank_name=settings.bank_name,
    )


async def update_member_registration_settings(
    db: Session,
    membership_fee: Decimal,
    qr_image: UploadFile | None,
    updated_by: User,
    *,
    account_number: str | None = None,
    ifsc_code: str | None = None,
    bank_name: str | None = None,
) -> MemberRegistrationSettingsOut:
    settings = db.get(MemberRegistrationSettings, 1)
    get_active_share_setting(db)
    uploaded_url = await _upload_qr_image(qr_image) if qr_image is not None else None
    bank_details = (account_number, ifsc_code, bank_name)
    if any(value is not None for value in bank_details):
        if any(value is None or not value.strip() for value in bank_details):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Provide account_number, ifsc_code, and bank_name together",
            )
        account_number = account_number.strip()
        ifsc_code = ifsc_code.strip().upper()
        bank_name = bank_name.strip()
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
            account_number=account_number,
            ifsc_code=ifsc_code,
            bank_name=bank_name,
            updated_by=updated_by.id,
        )
        db.add(settings)
    else:
        settings.membership_fee = membership_fee
        if uploaded_url is not None:
            settings.qr_image_url = uploaded_url
        if account_number is not None:
            settings.account_number = account_number
            settings.ifsc_code = ifsc_code
            settings.bank_name = bank_name
        settings.updated_by = updated_by.id

    db.commit()
    db.refresh(settings)
    return _to_out(db, settings)
