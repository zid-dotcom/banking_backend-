import base64
import hashlib
import hmac
import logging
import os
from datetime import date
from datetime import datetime
import secrets
from uuid import uuid4

from cryptography.fernet import Fernet
from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.member_application import MemberApplication
from app.models.member_registration_settings import MemberRegistrationSettings
from app.models.office import Office
from app.models.role import Role
from app.models.user import User
from app.schemas.member_registration import (
    AgentReferralCodeOut,
    MemberApplicationSubmission,
    MemberApplicationSubmissionOut,
    PaymentVerificationDecision,
    PaymentVerificationOut,
    PendingPaymentApplicationOut,
)
from app.services.cost_centre_service import lock_cost_centre_for_branch
from app.services.object_storage_service import (
    create_private_download_url,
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

    referral_user = None
    if data.referral_code:
        referral_user = (
            db.query(User)
            .filter(
                User.referral_code == data.referral_code,
                User.is_active.is_(True),
            )
            .first()
        )
        referral_role = db.get(Role, referral_user.role_id) if referral_user else None
        if (
            referral_user is None
            or referral_role is None
            or referral_role.code != "COLLECTION_AGENT"
            or not is_office_active(db, referral_user.office_id)
        ):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Referral code not found")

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
        referral_code=referral_user.referral_code if referral_user else None,
        referred_by_user_id=referral_user.id if referral_user else None,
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


def _require_collection_agent(db: Session, user: User) -> None:
    role = db.get(Role, user.role_id)
    if not role or role.code != "COLLECTION_AGENT":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only collection agents can create a referral code",
        )


def _referral_code_out(user: User) -> AgentReferralCodeOut:
    if not user.referral_code:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Referral code not found")
    return AgentReferralCodeOut(
        referral_code=user.referral_code,
        person_name=user.full_name,
    )


def create_agent_referral_code(db: Session, user: User) -> AgentReferralCodeOut:
    _require_collection_agent(db, user)
    if user.referral_code:
        return _referral_code_out(user)

    for _ in range(3):
        user.referral_code = f"CA-{secrets.token_hex(6).upper()}"
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            db.refresh(user)
            if user.referral_code:
                return _referral_code_out(user)
            continue
        db.refresh(user)
        return _referral_code_out(user)

    raise HTTPException(
        status.HTTP_409_CONFLICT,
        "Could not generate a unique referral code; retry the request",
    )


def get_agent_referral_code(db: Session, user: User) -> AgentReferralCodeOut:
    _require_collection_agent(db, user)
    return _referral_code_out(user)


def get_referral_person(
    db: Session,
    code: str,
) -> AgentReferralCodeOut:
    user = db.query(User).filter(User.referral_code == code.upper()).first()
    if not user or not user.is_active or not is_office_active(db, user.office_id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Referral code not found")
    role = db.get(Role, user.role_id)
    if not role or role.code != "COLLECTION_AGENT":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Referral code not found")
    return _referral_code_out(user)


async def list_pending_payment_applications(
    db: Session,
    reviewer: User,
) -> list[PendingPaymentApplicationOut]:
    branch = db.get(Office, reviewer.office_id)
    if not branch or branch.office_type != "branch":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to a branch to verify payments",
        )
    applications = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.branch_office_id == branch.id,
            MemberApplication.payment_status == "pending_verification",
        )
        .order_by(MemberApplication.created_at)
        .all()
    )
    result = []
    for application in applications:
        referral_person = (
            db.get(User, application.referred_by_user_id)
            if application.referred_by_user_id
            else None
        )
        result.append(
            PendingPaymentApplicationOut(
                application_code=application.application_code,
                full_name=application.full_name,
                phone=application.phone,
                payment_transaction_id=application.payment_transaction_id,
                membership_fee=application.membership_fee,
                payment_screenshot_url=await create_private_download_url(
                    application.payment_proof_key
                ),
                referral_code=application.referral_code,
                referral_person_name=referral_person.full_name if referral_person else None,
                created_at=application.created_at,
            )
        )
    return result


def verify_member_application_payment(
    db: Session,
    application_code: str,
    decision: PaymentVerificationDecision,
    reviewer: User,
) -> PaymentVerificationOut:
    branch = db.get(Office, reviewer.office_id)
    if not branch or branch.office_type != "branch":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to a branch to verify payments",
        )
    application = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.application_code == application_code,
            MemberApplication.branch_office_id == branch.id,
        )
        .with_for_update()
        .first()
    )
    if not application:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member application not found")
    if application.payment_status != "pending_verification":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Application payment has already been reviewed",
        )
    if application.submitted_by == reviewer.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The staff member who submitted the application cannot verify its payment",
        )

    if decision.status == "credited":
        lock_cost_centre_for_branch(db, branch.id)
        application.payment_status = "credited"
        application.application_status = "approval_pending"
    else:
        application.payment_status = "rejected"
        application.application_status = "rejected"
    application.payment_reviewed_by = reviewer.id
    application.payment_reviewed_at = datetime.utcnow()
    application.payment_review_note = decision.note.strip() if decision.note else None
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to record member application payment review")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save payment verification",
        ) from exc

    return PaymentVerificationOut(
        application_code=application.application_code,
        payment_status=application.payment_status,
        application_status=application.application_status,
        payment_review_note=application.payment_review_note,
    )
