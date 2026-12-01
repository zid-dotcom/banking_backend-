import base64
import hashlib
import hmac
import logging
import os
from datetime import date
from uuid import uuid4

from cryptography.fernet import Fernet
from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.member_application import MemberApplication
from app.models.member_registration_settings import MemberRegistrationSettings
from app.models.office import Office
from app.models.user import User
from app.schemas.member_registration import (
    MemberApplicationSubmission,
    MemberApplicationSubmissionOut,
)
from app.services.object_storage_service import (
    delete_private_objects,
    read_image_upload,
    upload_image_data,
)

logger = logging.getLogger(__name__)


def _aadhaar_cipher() -> tuple[Fernet, bytes]:
    key = os.getenv("AADHAAR_ENCRYPTION_KEY")
    if not key:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Aadhaar encryption is not configured",
        )
    try:
        encoded_key = key.encode()
        return Fernet(encoded_key), base64.urlsafe_b64decode(encoded_key)
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Aadhaar encryption key is invalid",
        ) from exc


async def _cleanup_uploaded_objects(object_keys: list[str]) -> None:
    try:
        await delete_private_objects(object_keys)
    except HTTPException:
        logger.exception("Could not clean up uploaded member application documents")


async def submit_member_application(
    db: Session,
    data: MemberApplicationSubmission,
    aadhaar_front: UploadFile,
    aadhaar_back: UploadFile,
    payment_screenshot: UploadFile,
    submitted_by: User,
) -> MemberApplicationSubmissionOut:
    branch = db.get(Office, submitted_by.office_id)
    if not branch or branch.office_type != "branch":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to a branch to register members",
        )

    settings = db.get(MemberRegistrationSettings, 1)
    if settings is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Member registration fee and payment QR have not been configured",
        )

    cipher, lookup_key = _aadhaar_cipher()
    aadhaar_hash = hmac.new(
        lookup_key,
        b"member-aadhaar:" + data.aadhaar_number.encode(),
        hashlib.sha256,
    ).hexdigest()
    if (
        db.query(MemberApplication.id)
        .filter(MemberApplication.aadhaar_lookup_hash == aadhaar_hash)
        .first()
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "An application with this Aadhaar number already exists",
        )
    if (
        db.query(MemberApplication.id)
        .filter(
            MemberApplication.payment_transaction_id
            == data.payment_transaction_id
        )
        .first()
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This payment transaction ID has already been submitted",
        )

    documents = [
        ("aadhaar_front", aadhaar_front, "member-registration/documents/aadhaar"),
        ("aadhaar_back", aadhaar_back, "member-registration/documents/aadhaar"),
        (
            "payment_screenshot",
            payment_screenshot,
            "member-registration/documents/payments",
        ),
    ]
    validated_uploads = []
    for label, upload, key_prefix in documents:
        image_data, content_type, extension = await read_image_upload(upload)
        validated_uploads.append(
            (label, image_data, content_type, extension, key_prefix)
        )

    uploaded_keys: list[str] = []
    document_keys: dict[str, str] = {}
    try:
        for label, image_data, content_type, extension, key_prefix in validated_uploads:
            object_key, _ = await upload_image_data(
                image_data,
                content_type,
                extension,
                key_prefix,
            )
            uploaded_keys.append(object_key)
            document_keys[label] = object_key
    except HTTPException:
        await _cleanup_uploaded_objects(uploaded_keys)
        raise

    pan_encrypted = (
        cipher.encrypt(data.pan_number.encode()).decode()
        if data.pan_number is not None
        else None
    )
    application = MemberApplication(
        application_code=f"MA-{uuid4().hex.upper()}",
        full_name=data.full_name,
        date_of_birth=date.fromisoformat(data.date_of_birth)
        if data.date_of_birth
        else None,
        phone=data.phone,
        email=data.email,
        address=data.address,
        aadhaar_encrypted=cipher.encrypt(data.aadhaar_number.encode()).decode(),
        aadhaar_last4=data.aadhaar_number[-4:],
        aadhaar_lookup_hash=aadhaar_hash,
        aadhaar_front_key=document_keys["aadhaar_front"],
        aadhaar_back_key=document_keys["aadhaar_back"],
        pan_encrypted=pan_encrypted,
        nominee_name=data.nominee_name,
        nominee_relationship=data.nominee_relationship,
        nominee_phone=data.nominee_phone,
        payment_transaction_id=data.payment_transaction_id,
        payment_proof_key=document_keys["payment_screenshot"],
        membership_fee=settings.membership_fee,
        payment_status="pending_verification",
        application_status="payment_pending",
        branch_office_id=branch.id,
        submitted_by=submitted_by.id,
    )
    db.add(application)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        await _cleanup_uploaded_objects(uploaded_keys)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A duplicate Aadhaar number or payment transaction ID was submitted",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        await _cleanup_uploaded_objects(uploaded_keys)
        logger.exception("Failed to save member application")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save member application",
        ) from exc

    return MemberApplicationSubmissionOut(
        application_code=application.application_code,
        branch_office_code=branch.code,
        membership_fee=application.membership_fee,
        payment_status=application.payment_status,
        application_status=application.application_status,
    )
