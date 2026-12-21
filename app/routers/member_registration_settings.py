from decimal import Decimal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.member_registration_settings import (
    MemberRegistrationBankDetailsOut,
    MemberRegistrationSettingsOut,
)
from app.services import member_registration_settings_service

router = APIRouter()


@router.put(
    "/superadmin/settings/member-registration",
    response_model=MemberRegistrationSettingsOut,
    tags=["Super Admin Member Registration Settings"],
    summary="Set member registration fee and payment QR",
    description=(
        "**Allowed roles:** SUPER_ADMIN. Upload a PNG, JPEG, or WebP QR image. "
        "Provide account_number, ifsc_code, and bank_name together when setting or "
        "updating bank details. Omit qr_image to keep the current image; omit bank "
        "details to keep their current values."
    ),
)
async def superadmin_update_member_registration_settings(
    membership_fee: Decimal = Form(gt=0, max_digits=12, decimal_places=2),
    qr_image: UploadFile | None = File(default=None),
    account_number: str | None = Form(default=None, max_length=34),
    ifsc_code: str | None = Form(default=None, max_length=11),
    bank_name: str | None = Form(default=None, max_length=150),
    db: Session = Depends(get_db),
    user: User = Depends(require_roles()),
):
    return await member_registration_settings_service.update_member_registration_settings(
        db,
        membership_fee,
        qr_image,
        updated_by=user,
        account_number=account_number,
        ifsc_code=ifsc_code,
        bank_name=bank_name,
    )


@router.get(
    "/superadmin/settings/member-registration",
    response_model=MemberRegistrationSettingsOut,
    tags=["Super Admin Member Registration Settings"],
    summary="Get member registration settings",
    description="**Allowed roles:** SUPER_ADMIN",
)
def superadmin_get_member_registration_settings(
    db: Session = Depends(get_db),
    _=Depends(require_roles()),
):
    return member_registration_settings_service.get_member_registration_settings(db)


@router.get(
    "/public/member-registration/settings",
    response_model=MemberRegistrationSettingsOut,
    tags=["Public APIs"],
    summary="Get fee and QR image for member registration",
    description=(
        "Returns the registration fee, active share price, required initial share "
        "count, share total, combined amount due, and payment QR image URL."
    ),
)
def public_get_member_registration_settings(db: Session = Depends(get_db)):
    return member_registration_settings_service.get_member_registration_settings(db)


@router.get(
    "/accountant/member-registration/bank-details",
    response_model=MemberRegistrationBankDetailsOut,
    tags=["Branch Accountant Member Registration APIs"],
    summary="Get bank details configured by Super Admin",
)
def accountant_get_member_registration_bank_details(
    db: Session = Depends(get_db),
    _=Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return member_registration_settings_service.get_member_registration_bank_details(
        db
    )
