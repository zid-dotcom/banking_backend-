import hashlib
import hmac
import logging
from datetime import date, datetime
from decimal import Decimal
import secrets
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.core.employee_codes import office_member_code_prefix
from app.core.pii import aadhaar_cipher
from app.models.employee import Employee
from app.models.member_application import MemberApplication
from app.models.member_registration_settings import MemberRegistrationSettings
from app.models.office import Office
from app.models.role import Role
from app.models.user import User
from app.schemas.member_registration import (
    ApprovedMemberOut,
    CashAccountantDecision,
    CashierReceiptDecision,
    InitialRegistrationSharesOut,
    MemberApplicationApprovalDecision,
    MemberApplicationApprovalOut,
    MemberApplicationSubmission,
    MemberApplicationSubmissionOut,
    MemberRegistrationWorkflowAuditOut,
    ReferralCodeOut,
    PendingCashApplicationOut,
    PaymentVerificationDecision,
    PaymentVerificationOut,
    PendingManagerApprovalOut,
    PendingPaymentApplicationOut,
    RegisteredByOut,
    WorkflowActorOut,
)
from app.services.cost_centre_service import lock_cost_centre_for_branch
from app.services.branch_cash_workflow_receipt_service import (
    record_cashier_workflow_payment,
)
from app.services.object_storage_service import (
    create_private_download_url,
    delete_private_objects,
    read_image_upload,
    upload_image_data,
)
from app.services.registration_share_service import (
    create_initial_registration_share,
    get_active_share_setting,
    get_initial_registration_share,
    registration_share_details,
)

logger = logging.getLogger(__name__)


def _registered_by(db: Session, user: User) -> RegisteredByOut:
    role = db.get(Role, user.role_id)
    if not role:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Registering staff role not found",
        )
    employee = db.get(Employee, user.employee_id) if user.employee_id else None
    return RegisteredByOut(
        referral_code=user.referral_code,
        staff_code=employee.employee_code if employee else user.username,
        name=user.full_name,
        role=role.name,
    )


def _workflow_actor_out(
    db: Session,
    user_id: int | None,
) -> WorkflowActorOut | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Member application audit references a missing user",
        )
    role = db.get(Role, user.role_id)
    if not role:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Member application audit references a user without a role",
        )
    employee = db.get(Employee, user.employee_id) if user.employee_id else None
    return WorkflowActorOut(
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        staff_code=employee.employee_code if employee else user.username,
        role=role.name,
        role_code=role.code,
    )


def _pending_member_numbers(
    application: MemberApplication,
) -> tuple[str, str | None, str | None]:
    cipher, _ = aadhaar_cipher()
    aadhaar_number = cipher.decrypt(application.aadhaar_encrypted.encode()).decode()
    pan_number = None
    pan_last4 = None
    if application.pan_encrypted:
        pan_number = cipher.decrypt(application.pan_encrypted.encode()).decode()
        pan_last4 = pan_number[-4:]
    return aadhaar_number, pan_number, pan_last4


def _pending_nominee_numbers(
    application: MemberApplication,
) -> tuple[str | None, str | None, str | None]:
    cipher, _ = aadhaar_cipher()
    nominee_aadhaar_number = (
        cipher.decrypt(application.nominee_aadhaar_encrypted.encode()).decode()
        if application.nominee_aadhaar_encrypted
        else None
    )
    nominee_pan_number = (
        cipher.decrypt(application.nominee_pan_encrypted.encode()).decode()
        if application.nominee_pan_encrypted
        else None
    )
    nominee_pan_last4 = (
        application.nominee_pan_last4
        if nominee_pan_number
        else None
    )
    return nominee_aadhaar_number, nominee_pan_number, nominee_pan_last4


async def _pending_member_details(
    application: MemberApplication,
) -> dict[str, date | str | None]:
    aadhaar_number, pan_number, pan_last4 = _pending_member_numbers(application)
    (
        nominee_aadhaar_number,
        nominee_pan_number,
        nominee_pan_last4,
    ) = _pending_nominee_numbers(application)
    return {
        "date_of_birth": application.date_of_birth,
        "email": application.email,
        "address": application.address,
        "aadhaar_number": aadhaar_number,
        "aadhaar_last4": application.aadhaar_last4,
        "pan_number": pan_number,
        "pan_last4": pan_last4,
        "aadhaar_front_url": await create_private_download_url(
            application.aadhaar_front_key
        ),
        "aadhaar_back_url": await create_private_download_url(
            application.aadhaar_back_key
        ),
        "member_photo_url": (
            await create_private_download_url(application.member_photo_key)
            if application.member_photo_key
            else None
        ),
        "member_signature_url": (
            await create_private_download_url(application.member_signature_key)
            if application.member_signature_key
            else None
        ),
        "nominee_date_of_birth": application.nominee_date_of_birth,
        "nominee_aadhaar_number": nominee_aadhaar_number,
        "nominee_aadhaar_last4": application.nominee_aadhaar_last4,
        "nominee_pan_number": nominee_pan_number,
        "nominee_aadhaar_front_url": (
            await create_private_download_url(application.nominee_aadhaar_front_key)
            if application.nominee_aadhaar_front_key
            else None
        ),
        "nominee_aadhaar_back_url": (
            await create_private_download_url(application.nominee_aadhaar_back_key)
            if application.nominee_aadhaar_back_key
            else None
        ),
        "nominee_pan_last4": nominee_pan_last4,
        "payment_screenshot_url": (
            await create_private_download_url(application.payment_proof_key)
            if application.payment_proof_key
            else None
        ),
    }


def _workflow_audit_out(
    db: Session,
    application: MemberApplication,
) -> MemberRegistrationWorkflowAuditOut:
    return MemberRegistrationWorkflowAuditOut(
        submitted_by=_workflow_actor_out(db, application.submitted_by),
        cash_received_by=_workflow_actor_out(
            db,
            application.cash_received_by_user_id,
        ),
        cash_received_at=application.cash_received_at,
        cashier_reviewed_by=_workflow_actor_out(
            db,
            application.cashier_reviewed_by_user_id,
        ),
        cashier_reviewed_at=application.cashier_reviewed_at,
        cashier_review_note=application.cashier_review_note,
        payment_reviewed_by=_workflow_actor_out(
            db,
            application.payment_reviewed_by,
        ),
        payment_reviewed_at=application.payment_reviewed_at,
        payment_review_note=application.payment_review_note,
        district_forwarded_by=_workflow_actor_out(
            db,
            application.district_forwarded_by_user_id,
        ),
        district_forwarded_at=application.district_forwarded_at,
        district_verified_by=_workflow_actor_out(
            db,
            application.district_verified_by_user_id,
        ),
        district_verified_at=application.district_verified_at,
        district_verification_note=application.district_verification_note,
        branch_forwarded_to_manager_by=_workflow_actor_out(
            db,
            application.branch_forwarded_to_manager_by_user_id,
        ),
        branch_forwarded_to_manager_at=application.branch_forwarded_to_manager_at,
        final_decision_by=_workflow_actor_out(db, application.approved_by),
        final_decision_at=application.approved_at,
        final_decision_status=(
            application.application_status
            if application.application_status in {"approved", "rejected"}
            else None
        ),
        final_decision_note=application.rejection_reason,
    )


def _registration_share_response_fields(
    db: Session,
    application: MemberApplication,
) -> dict[str, InitialRegistrationSharesOut | Decimal | None]:
    registration_shares, total_due = registration_share_details(db, application)
    return {
        "registration_shares": registration_shares,
        "total_due": total_due,
    }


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
    member_photo: UploadFile,
    member_signature: UploadFile,
    nominee_aadhaar_front: UploadFile,
    nominee_aadhaar_back: UploadFile,
    payment_screenshot: UploadFile | None,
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
    share_setting = get_active_share_setting(db)

    if data.payment_method == "online":
        if not data.payment_transaction_id or payment_screenshot is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Online payment requires transaction ID and payment screenshot",
            )
    elif payment_screenshot is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Payment screenshot is only required for online payments",
        )

    cipher, lookup_key = aadhaar_cipher()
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
    if data.payment_transaction_id and (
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
        if (
            referral_user is None
            or not is_office_active(db, referral_user.office_id)
        ):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Referral code not found")
    registered_by = _registered_by(db, submitted_by)

    documents = [
        ("aadhaar_front", aadhaar_front, "member-registration/documents/aadhaar"),
        ("aadhaar_back", aadhaar_back, "member-registration/documents/aadhaar"),
        ("member_photo", member_photo, "member-registration/documents/member-photos"),
        (
            "member_signature",
            member_signature,
            "member-registration/documents/member-signatures",
        ),
        (
            "nominee_aadhaar_front",
            nominee_aadhaar_front,
            "member-registration/documents/nominee-aadhaar",
        ),
        (
            "nominee_aadhaar_back",
            nominee_aadhaar_back,
            "member-registration/documents/nominee-aadhaar",
        ),
    ]
    if payment_screenshot is not None:
        documents.append(
            (
                "payment_screenshot",
                payment_screenshot,
                "member-registration/documents/payments",
            )
        )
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
    nominee_pan_encrypted = (
        cipher.encrypt(data.nominee_pan_number.encode()).decode()
        if data.nominee_pan_number is not None
        else None
    )
    application = MemberApplication(
        application_code=f"MA-{uuid4().hex.upper()}",
        full_name=data.full_name,
        date_of_birth=date.fromisoformat(data.date_of_birth),
        phone=data.phone,
        email=data.email,
        address=data.address,
        aadhaar_encrypted=cipher.encrypt(data.aadhaar_number.encode()).decode(),
        aadhaar_last4=data.aadhaar_number[-4:],
        aadhaar_lookup_hash=aadhaar_hash,
        aadhaar_front_key=document_keys["aadhaar_front"],
        aadhaar_back_key=document_keys["aadhaar_back"],
        member_photo_key=document_keys["member_photo"],
        member_signature_key=document_keys["member_signature"],
        pan_encrypted=pan_encrypted,
        nominee_date_of_birth=date.fromisoformat(data.nominee_date_of_birth),
        nominee_name=data.nominee_name,
        nominee_relationship=data.nominee_relationship,
        nominee_phone=data.nominee_phone,
        nominee_aadhaar_encrypted=cipher.encrypt(
            data.nominee_aadhaar_number.encode()
        ).decode(),
        nominee_aadhaar_last4=data.nominee_aadhaar_number[-4:],
        nominee_aadhaar_front_key=document_keys["nominee_aadhaar_front"],
        nominee_aadhaar_back_key=document_keys["nominee_aadhaar_back"],
        nominee_pan_encrypted=nominee_pan_encrypted,
        nominee_pan_last4=(
            data.nominee_pan_number[-4:] if data.nominee_pan_number else None
        ),
        payment_method=data.payment_method,
        payment_transaction_id=data.payment_transaction_id,
        payment_proof_key=document_keys.get("payment_screenshot"),
        membership_fee=settings.membership_fee,
        payment_status=(
            "pending_verification"
            if data.payment_method == "online"
            else "cash_pending_cashier"
        ),
        application_status=(
            "payment_pending"
        ),
        branch_office_id=branch.id,
        submitted_by=submitted_by.id,
        registered_by_referral_code=submitted_by.referral_code,
        registered_by_staff_code=registered_by.staff_code,
        registered_by_name=submitted_by.full_name,
        registered_by_role=registered_by.role,
        referral_code=referral_user.referral_code if referral_user else None,
        referred_by_user_id=referral_user.id if referral_user else None,
    )
    db.add(application)
    try:
        db.flush()
        create_initial_registration_share(
            db,
            application,
            submitted_by.id,
            share_setting.share_amount,
        )
        db.commit()
    except HTTPException:
        db.rollback()
        await _cleanup_uploaded_objects(uploaded_keys)
        raise
    except IntegrityError as exc:
        db.rollback()
        await _cleanup_uploaded_objects(uploaded_keys)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A duplicate member application, initial share allocation, Aadhaar "
            "number, or payment transaction ID was submitted",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        await _cleanup_uploaded_objects(uploaded_keys)
        logger.exception("Failed to save member application")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save member application",
        ) from exc

    registration_shares, total_due = registration_share_details(db, application)
    if registration_shares is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Initial registration shares were not saved",
        )
    return MemberApplicationSubmissionOut(
        application_code=application.application_code,
        branch_office_code=branch.code,
        membership_fee=application.membership_fee,
        registration_shares=registration_shares,
        total_due=total_due,
        payment_method=application.payment_method,
        payment_status=application.payment_status,
        application_status=application.application_status,
        registered_by=registered_by,
        workflow_audit=_workflow_audit_out(db, application),
    )


def _referral_code_out(user: User) -> ReferralCodeOut:
    if not user.referral_code:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Referral code not found")
    return ReferralCodeOut(
        referral_code=user.referral_code,
        person_name=user.full_name,
    )


def create_referral_code(db: Session, user: User) -> ReferralCodeOut:
    if user.referral_code:
        return _referral_code_out(user)

    for _ in range(3):
        user.referral_code = f"ST-{secrets.token_hex(6).upper()}"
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


def get_referral_code(db: Session, user: User) -> ReferralCodeOut:
    return _referral_code_out(user)


def get_referral_person(
    db: Session,
    code: str,
) -> ReferralCodeOut:
    user = db.query(User).filter(User.referral_code == code.upper()).first()
    if not user or not user.is_active or not is_office_active(db, user.office_id):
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
            MemberApplication.payment_method == "online",
            MemberApplication.payment_status.in_(
                (
                    "pending_verification",
                    "not_credited",
                    "credited",
                    "district_credited",
                    "district_not_credited",
                )
            ),
            MemberApplication.branch_forwarded_to_manager_at.is_(None),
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
                **await _pending_member_details(application),
                phone=application.phone,
                payment_transaction_id=application.payment_transaction_id or "",
                membership_fee=application.membership_fee,
                **_registration_share_response_fields(db, application),
                payment_method=application.payment_method,
                payment_status=application.payment_status,
                nominee_name=application.nominee_name,
                nominee_relationship=application.nominee_relationship,
                nominee_phone=application.nominee_phone,
                referral_code=application.referral_code,
                referral_person_name=referral_person.full_name if referral_person else None,
                registered_by=(
                    RegisteredByOut(
                        referral_code=application.registered_by_referral_code,
                        staff_code=application.registered_by_staff_code or "",
                        name=application.registered_by_name or "",
                        role=application.registered_by_role or "",
                    )
                    if application.registered_by_name
                    else None
                ),
                workflow_audit=_workflow_audit_out(db, application),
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
    if application.payment_method != "online":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This payment-verification endpoint is for online payments only",
        )
    if application.payment_status not in (
        "pending_verification",
        "not_credited",
        "district_not_credited",
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Application is not awaiting Branch Accountant verification",
        )
    now = datetime.utcnow()
    if decision.status == "credited":
        try:
            lock_cost_centre_for_branch(db, branch.id)
        except HTTPException:
            db.rollback()
            raise
        application.payment_status = "credited"
    else:
        application.payment_status = "not_credited"
        application.application_status = "payment_pending"
    application.payment_reviewed_by = reviewer.id
    application.payment_reviewed_at = now
    application.payment_review_note = decision.note.strip() if decision.note else None
    registration_share = get_initial_registration_share(
        db,
        application,
        for_update=True,
    )
    if registration_share is not None:
        registration_share.branch_accountant_id = reviewer.id
        registration_share.branch_accountant_verified_at = now
        if decision.status == "credited":
            registration_share.branch_verified_by = reviewer.id
            registration_share.branch_verified_at = now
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
        **_registration_share_response_fields(db, application),
        workflow_audit=_workflow_audit_out(db, application),
    )


def _require_role(db: Session, user: User, role_code: str) -> None:
    role = db.get(Role, user.role_id)
    if not role or role.code != role_code:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Only {role_code.replace('_', ' ').title()} can perform this action",
        )


def _branch_accountant_branch(db: Session, user: User) -> Office:
    _require_role(db, user, "BRANCH_ACCOUNTANT")
    branch = db.get(Office, user.office_id)
    if not branch or branch.office_type != "branch":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to a branch",
        )
    if not branch.district_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Your branch has no district office assigned",
        )
    return branch


def forward_member_application_to_district(
    db: Session,
    application_code: str,
    accountant: User,
) -> PaymentVerificationOut:
    branch = _branch_accountant_branch(db, accountant)
    district_accountants = (
        db.query(User)
        .join(Role, Role.id == User.role_id)
        .filter(
            User.office_id == branch.district_id,
            User.is_active.is_(True),
            Role.code == "DISTRICT_ACCOUNTANT",
        )
        .order_by(User.id)
        .all()
    )
    if not any(is_office_active(db, user.office_id) for user in district_accountants):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "No active District Accountant is assigned to this district",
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
    if application.payment_method != "online":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only online-payment applications can be forwarded for bank verification",
        )
    if application.payment_status not in (
        "pending_verification",
        "not_credited",
        "district_not_credited",
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Application is not eligible for District Accountant verification",
        )

    application.payment_status = "awaiting_district_verification"
    application.district_forwarded_by_user_id = accountant.id
    now = datetime.utcnow()
    application.district_forwarded_at = now
    registration_share = get_initial_registration_share(
        db,
        application,
        for_update=True,
    )
    if registration_share is not None:
        registration_share.branch_accountant_forwarded_by = accountant.id
        registration_share.branch_accountant_forwarded_at = now
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to forward member application to district accountant")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not forward application to District Accountant",
        ) from exc
    return PaymentVerificationOut(
        application_code=application.application_code,
        payment_status=application.payment_status,
        application_status=application.application_status,
        payment_review_note=None,
        **_registration_share_response_fields(db, application),
        workflow_audit=_workflow_audit_out(db, application),
    )


async def list_district_pending_payment_applications(
    db: Session,
    district_accountant: User,
) -> list[PendingPaymentApplicationOut]:
    _require_role(db, district_accountant, "DISTRICT_ACCOUNTANT")
    district = db.get(Office, district_accountant.office_id)
    if not district or district.office_type != "district":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to a district office",
        )
    applications = (
        db.query(MemberApplication)
        .join(Office, Office.id == MemberApplication.branch_office_id)
        .filter(
            Office.district_id == district.id,
            MemberApplication.payment_method == "online",
            MemberApplication.payment_status == "awaiting_district_verification",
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
                **await _pending_member_details(application),
                phone=application.phone,
                payment_transaction_id=application.payment_transaction_id or "",
                membership_fee=application.membership_fee,
                **_registration_share_response_fields(db, application),
                payment_method=application.payment_method,
                payment_status=application.payment_status,
                nominee_name=application.nominee_name,
                nominee_relationship=application.nominee_relationship,
                nominee_phone=application.nominee_phone,
                referral_code=application.referral_code,
                referral_person_name=referral_person.full_name if referral_person else None,
                registered_by=(
                    RegisteredByOut(
                        referral_code=application.registered_by_referral_code,
                        staff_code=application.registered_by_staff_code or "",
                        name=application.registered_by_name or "",
                        role=application.registered_by_role or "",
                    )
                    if application.registered_by_name
                    else None
                ),
                workflow_audit=_workflow_audit_out(db, application),
                created_at=application.created_at,
            )
        )
    return result


def verify_member_application_payment_as_district(
    db: Session,
    application_code: str,
    decision: PaymentVerificationDecision,
    district_accountant: User,
) -> PaymentVerificationOut:
    _require_role(db, district_accountant, "DISTRICT_ACCOUNTANT")
    district = db.get(Office, district_accountant.office_id)
    if not district or district.office_type != "district":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to a district office",
        )
    application = (
        db.query(MemberApplication)
        .join(Office, Office.id == MemberApplication.branch_office_id)
        .filter(
            MemberApplication.application_code == application_code,
            Office.district_id == district.id,
        )
        .with_for_update()
        .first()
    )
    if not application:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member application not found")
    if (
        application.payment_method != "online"
        or application.payment_status != "awaiting_district_verification"
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Application is not awaiting District Accountant verification",
        )
    if application.submitted_by == district_accountant.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The staff member who submitted the application cannot verify its payment",
        )

    branch = db.get(Office, application.branch_office_id)
    now = datetime.utcnow()
    if decision.status == "credited":
        try:
            lock_cost_centre_for_branch(db, branch.id)
        except HTTPException:
            db.rollback()
            raise
        application.payment_status = "district_credited"
    else:
        application.payment_status = "district_not_credited"
    application.district_verified_by_user_id = district_accountant.id
    application.district_verified_at = now
    application.district_verification_note = decision.note.strip() if decision.note else None
    registration_share = get_initial_registration_share(
        db,
        application,
        for_update=True,
    )
    if registration_share is not None:
        registration_share.district_accountant_id = district_accountant.id
        registration_share.district_accountant_verified_at = now
        if decision.status == "credited":
            registration_share.district_credited_at = now
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to save District Accountant payment verification")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save District Accountant verification",
        ) from exc
    return PaymentVerificationOut(
        application_code=application.application_code,
        payment_status=application.payment_status,
        application_status=application.application_status,
        payment_review_note=application.district_verification_note,
        **_registration_share_response_fields(db, application),
        workflow_audit=_workflow_audit_out(db, application),
    )


def forward_district_credited_application_to_manager(
    db: Session,
    application_code: str,
    accountant: User,
) -> PaymentVerificationOut:
    branch = _branch_accountant_branch(db, accountant)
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
    if (
        application.payment_method != "online"
        or application.payment_status not in ("credited", "district_credited")
        or application.application_status == "approval_pending"
        or application.branch_forwarded_to_manager_at is not None
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only credited, unforwarded online applications can be forwarded to the Branch Manager",
        )
    was_district_credited = application.payment_status == "district_credited"
    application.payment_status = "credited"
    application.application_status = "approval_pending"
    application.branch_forwarded_to_manager_by_user_id = accountant.id
    now = datetime.utcnow()
    application.branch_forwarded_to_manager_at = now
    registration_share = get_initial_registration_share(
        db,
        application,
        for_update=True,
    )
    if registration_share is not None and was_district_credited:
        registration_share.branch_verified_by = accountant.id
        registration_share.branch_verified_at = now
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to forward credited application to branch manager")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not forward application to Branch Manager",
        ) from exc
    return PaymentVerificationOut(
        application_code=application.application_code,
        payment_status=application.payment_status,
        application_status=application.application_status,
        payment_review_note=application.district_verification_note,
        **_registration_share_response_fields(db, application),
        workflow_audit=_workflow_audit_out(db, application),
    )


async def list_branch_manager_pending_applications(
    db: Session,
    manager: User,
) -> list[PendingManagerApprovalOut]:
    _require_role(db, manager, "BRANCH_MANAGER")
    branch = db.get(Office, manager.office_id)
    if not branch or branch.office_type != "branch":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to a branch",
        )
    applications = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.branch_office_id == branch.id,
            MemberApplication.payment_method.in_(("online", "cash")),
            MemberApplication.payment_status.in_(("credited", "cash_approved")),
            MemberApplication.application_status == "approval_pending",
        )
        .order_by(MemberApplication.created_at)
        .all()
    )
    results = []
    for application in applications:
        registered_by = None
        if application.registered_by_name:
            registered_by = RegisteredByOut(
                referral_code=application.registered_by_referral_code,
                staff_code=application.registered_by_staff_code or "",
                name=application.registered_by_name,
                role=application.registered_by_role or "",
            )
        results.append(
            PendingManagerApprovalOut(
                application_code=application.application_code,
                full_name=application.full_name,
                phone=application.phone,
                **await _pending_member_details(application),
                payment_transaction_id=application.payment_transaction_id,
                membership_fee=application.membership_fee,
                **_registration_share_response_fields(db, application),
                payment_method=application.payment_method,
                nominee_name=application.nominee_name,
                nominee_relationship=application.nominee_relationship,
                nominee_phone=application.nominee_phone,
                registered_by=registered_by,
                workflow_audit=_workflow_audit_out(db, application),
                created_at=application.created_at,
            )
        )
    return results


async def list_approved_member_applications(
    db: Session,
    user: User,
    branch_code: str | None = None,
    member_code: str | None = None,
) -> list[ApprovedMemberOut]:
    role = db.get(Role, user.role_id)
    if not role:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "User role not found")

    query = (
        db.query(MemberApplication)
        .join(Office, Office.id == MemberApplication.branch_office_id)
        .filter(
            MemberApplication.application_status == "approved",
            Office.office_type == "branch",
        )
    )
    if member_code is not None:
        normalized_member_code = member_code.strip().upper()
        if not normalized_member_code:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "member_code cannot be blank",
            )
        query = query.filter(MemberApplication.member_code == normalized_member_code)
    scope_office = None
    scope_type = None
    full_details = role.code == "SUPER_ADMIN"
    include_document_urls = role.code in {
        "BRANCH_ACCOUNTANT",
        "BRANCH_MANAGER",
        "DISTRICT_ACCOUNTANT",
        "SUPER_ADMIN",
    }

    branch_roles = {"CASHIER", "BRANCH_ACCOUNTANT", "BRANCH_MANAGER"}
    district_roles = {"DISTRICT_ACCOUNTANT", "DISTRICT_MANAGER"}
    state_roles = {"STATE_ACCOUNTANT", "STATE_MANAGER", "STATE_COORDINATOR"}

    if role.code != "SUPER_ADMIN":
        scope_office = db.get(Office, user.office_id)
        if role.code in branch_roles:
            scope_type = "branch"
            if not scope_office or scope_office.office_type != scope_type:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    "Your account must be assigned to a branch",
                )
            query = query.filter(Office.id == scope_office.id)
        elif role.code in district_roles:
            scope_type = "district"
            if not scope_office or scope_office.office_type != scope_type:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    "Your account must be assigned to a district office",
                )
            query = query.filter(Office.district_id == scope_office.id)
        elif role.code in state_roles:
            scope_type = "state"
            if not scope_office or scope_office.office_type != scope_type:
                raise HTTPException(
                    status.HTTP_400_BAD_REQUEST,
                    "Your account must be assigned to a state office",
                )
            query = query.filter(Office.state_id == scope_office.id)
        else:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Your role cannot view approved member applications",
            )

    if branch_code:
        selected_branch = (
            db.query(Office)
            .filter(
                Office.code == branch_code,
                Office.office_type == "branch",
            )
            .first()
        )
        if not selected_branch:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Branch not found")
        if scope_type == "branch" and selected_branch.id != scope_office.id:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                "Branch not found within your office scope",
            )
        if scope_type == "district" and selected_branch.district_id != scope_office.id:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                "Branch not found within your office scope",
            )
        if scope_type == "state" and selected_branch.state_id != scope_office.id:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                "Branch not found within your office scope",
            )
        query = query.filter(Office.id == selected_branch.id)

    applications = query.order_by(
        MemberApplication.approved_at.desc(),
        MemberApplication.id.desc(),
    ).all()
    result = []
    for application in applications:
        branch = db.get(Office, application.branch_office_id)
        district = db.get(Office, branch.district_id) if branch.district_id else None
        state = db.get(Office, branch.state_id) if branch.state_id else None
        referred_by = (
            db.get(User, application.referred_by_user_id)
            if application.referred_by_user_id
            else None
        )
        registered_by = None
        if application.registered_by_name:
            registered_by = RegisteredByOut(
                referral_code=application.registered_by_referral_code,
                staff_code=application.registered_by_staff_code or "",
                name=application.registered_by_name,
                role=application.registered_by_role or "",
            )

        workflow_audit = _workflow_audit_out(db, application)
        final_approver = workflow_audit.final_decision_by
        member = ApprovedMemberOut(
            application_code=application.application_code,
            member_code=application.member_code,
            full_name=application.full_name,
            phone=application.phone,
            branch_code=branch.code,
            branch_name=branch.name,
            district_code=district.code if district else None,
            district_name=district.name if district else None,
            state_code=state.code if state else None,
            state_name=state.name if state else None,
            payment_method=application.payment_method,
            payment_status=application.payment_status,
            membership_fee=application.membership_fee,
            **_registration_share_response_fields(db, application),
            registered_by=registered_by,
            referral_code=application.referral_code,
            referral_person_name=referred_by.full_name if referred_by else None,
            approved_at=application.approved_at,
            created_at=application.created_at,
            approved_by_name=final_approver.name if final_approver else None,
            approved_by_role=final_approver.role if final_approver else None,
            workflow_audit=workflow_audit,
        )

        if include_document_urls:
            member = member.model_copy(
                update={
                    "aadhaar_front_url": await create_private_download_url(
                        application.aadhaar_front_key
                    ),
                    "aadhaar_back_url": await create_private_download_url(
                        application.aadhaar_back_key
                    ),
                    "member_photo_url": (
                        await create_private_download_url(application.member_photo_key)
                        if application.member_photo_key
                        else None
                    ),
                    "member_signature_url": (
                        await create_private_download_url(
                            application.member_signature_key
                        )
                        if application.member_signature_key
                        else None
                    ),
                    "nominee_aadhaar_front_url": (
                        await create_private_download_url(
                            application.nominee_aadhaar_front_key
                        )
                        if application.nominee_aadhaar_front_key
                        else None
                    ),
                    "nominee_aadhaar_back_url": (
                        await create_private_download_url(
                            application.nominee_aadhaar_back_key
                        )
                        if application.nominee_aadhaar_back_key
                        else None
                    ),
                    "payment_screenshot_url": (
                        await create_private_download_url(application.payment_proof_key)
                        if application.payment_proof_key
                        else None
                    ),
                }
            )

        if full_details:
            member = member.model_copy(
                update={
                    "date_of_birth": application.date_of_birth,
                    "email": application.email,
                    "address": application.address,
                    "aadhaar_last4": application.aadhaar_last4,
                    "payment_transaction_id": application.payment_transaction_id,
                    "nominee_name": application.nominee_name,
                    "nominee_relationship": application.nominee_relationship,
                    "nominee_phone": application.nominee_phone,
                    "nominee_date_of_birth": application.nominee_date_of_birth,
                    "nominee_aadhaar_last4": application.nominee_aadhaar_last4,
                    "nominee_pan_last4": (
                        application.nominee_pan_last4
                        if application.nominee_pan_encrypted
                        else None
                    ),
                }
            )
        result.append(member)
    return result


def _generate_member_code(
    db: Session,
    branch: Office,
    full_name: str,
) -> str:
    prefix = office_member_code_prefix(branch.name)
    if len(prefix) != 2:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Branch name must contain at least two letters to generate a member code",
        )

    conflicting_branch = next(
        (
            other
            for other in db.query(Office)
            .filter(
                Office.office_type == "branch",
                Office.id != branch.id,
            )
            .all()
            if office_member_code_prefix(other.name) == prefix
        ),
        None,
    )
    if conflicting_branch:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Branch name prefix {prefix} conflicts with branch {conflicting_branch.code}; rename one branch before approving members",
        )

    name_letters = [character for character in full_name if character.isalpha()]
    if not name_letters:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Member name must contain at least one letter to generate a member code",
        )
    initials = (name_letters[0] + name_letters[-1]).upper()

    existing_codes = (
        db.query(MemberApplication.member_code)
        .filter(MemberApplication.member_code.like(f"{prefix}%"))
        .all()
    )
    sequences = []
    for (member_code,) in existing_codes:
        if not member_code or not member_code.startswith(prefix):
            continue
        number = member_code[len(prefix) : -2]
        suffix = member_code[-2:]
        if number.isdigit() and suffix.isalpha():
            sequences.append(int(number))

    next_sequence = max(sequences, default=0) + 1
    return f"{prefix}{next_sequence:03d}{initials}"


def decide_member_application(
    db: Session,
    application_code: str,
    decision: MemberApplicationApprovalDecision,
    manager: User,
) -> MemberApplicationApprovalOut:
    _require_role(db, manager, "BRANCH_MANAGER")
    branch = (
        db.query(Office)
        .filter(Office.id == manager.office_id)
        .with_for_update()
        .first()
    )
    if not branch or branch.office_type != "branch":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to a branch",
        )
    application = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.application_code == application_code,
            MemberApplication.branch_office_id == branch.id,
            MemberApplication.payment_method.in_(("online", "cash")),
            MemberApplication.payment_status.in_(("credited", "cash_approved")),
            MemberApplication.application_status == "approval_pending",
        )
        .with_for_update()
        .first()
    )
    if not application:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Payment-approved application pending manager approval not found",
        )

    if decision.status == "approved":
        application.application_status = "approved"
        application.member_code = _generate_member_code(
            db,
            branch,
            application.full_name,
        )
        application.rejection_reason = None
    else:
        application.application_status = "rejected"
        application.rejection_reason = decision.note.strip()
    application.approved_by = manager.id
    now = datetime.utcnow()
    application.approved_at = now
    registration_share = get_initial_registration_share(
        db,
        application,
        for_update=True,
    )
    if registration_share is not None:
        if decision.status == "approved":
            registration_share.member_code = application.member_code
            registration_share.status = "APPROVED"
            registration_share.approved_by = manager.id
            registration_share.approved_at = now
        else:
            registration_share.status = "REJECTED"
            registration_share.rejected_by = manager.id
            registration_share.rejected_at = now
            registration_share.rejection_reason = application.rejection_reason
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Could not assign a unique member code; retry the approval",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to save Branch Manager membership decision")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save membership decision",
        ) from exc
    workflow_audit = _workflow_audit_out(db, application)
    final_approver = workflow_audit.final_decision_by
    return MemberApplicationApprovalOut(
        application_code=application.application_code,
        member_code=application.member_code,
        application_status=application.application_status,
        rejection_reason=application.rejection_reason,
        approved_by_name=final_approver.name if final_approver else None,
        approved_by_role=final_approver.role if final_approver else None,
        approved_at=application.approved_at,
        **_registration_share_response_fields(db, application),
        workflow_audit=workflow_audit,
    )


async def _cash_application_out(
    db: Session,
    application: MemberApplication,
) -> PendingCashApplicationOut:
    registered_by = None
    if application.registered_by_name:
        registered_by = RegisteredByOut(
            referral_code=application.registered_by_referral_code,
            staff_code=application.registered_by_staff_code or "",
            name=application.registered_by_name,
            role=application.registered_by_role or "",
        )
    return PendingCashApplicationOut(
        application_code=application.application_code,
        full_name=application.full_name,
        **await _pending_member_details(application),
        phone=application.phone,
        nominee_name=application.nominee_name,
        nominee_relationship=application.nominee_relationship,
        nominee_phone=application.nominee_phone,
        membership_fee=application.membership_fee,
        **_registration_share_response_fields(db, application),
        payment_status=application.payment_status,
        registered_by=registered_by,
        workflow_audit=_workflow_audit_out(db, application),
        created_at=application.created_at,
    )


def _cashier_branch(db: Session, cashier: User) -> Office:
    _require_role(db, cashier, "CASHIER")
    branch = db.get(Office, cashier.office_id)
    if not branch or branch.office_type != "branch":
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to a branch to verify cash",
        )
    return branch


async def list_pending_cashier_applications(
    db: Session,
    cashier: User,
) -> list[PendingCashApplicationOut]:
    branch = _cashier_branch(db, cashier)
    applications = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.branch_office_id == branch.id,
            MemberApplication.payment_method == "cash",
            MemberApplication.payment_status.in_(
                ("cash_pending_cashier", "cash_not_received")
            ),
        )
        .order_by(MemberApplication.created_at)
        .all()
    )
    return [
        await _cash_application_out(db, application)
        for application in applications
    ]


def verify_member_application_cash_receipt(
    db: Session,
    application_code: str,
    decision: CashierReceiptDecision,
    cashier: User,
) -> PaymentVerificationOut:
    branch = _cashier_branch(db, cashier)
    application = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.application_code == application_code,
            MemberApplication.branch_office_id == branch.id,
            MemberApplication.payment_method == "cash",
        )
        .with_for_update()
        .first()
    )
    if not application:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cash member application not found")
    if application.payment_status not in (
        "cash_pending_cashier",
        "cash_not_received",
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Application is not awaiting Cashier receipt verification",
        )
    registration_share = get_initial_registration_share(
        db,
        application,
        for_update=True,
    )
    now = datetime.utcnow()
    if decision.status == "received":
        try:
            lock_cost_centre_for_branch(db, branch.id)
        except HTTPException:
            db.rollback()
            raise
        record_cashier_workflow_payment(
            db,
            cashier,
            branch.id,
            "member_registration_payment",
            application.membership_fee
            + (
                registration_share.total_amount
                if registration_share is not None
                else Decimal("0.00")
            ),
            application.application_code,
            decision.note,
            member_application_id=application.id,
        )
        application.payment_status = "cash_received"
        application.cash_received_by_user_id = cashier.id
        application.cash_received_at = now
    else:
        application.payment_status = "cash_not_received"
        application.cash_received_by_user_id = None
        application.cash_received_at = None

    application.cashier_reviewed_by_user_id = cashier.id
    application.cashier_reviewed_at = now
    application.cashier_review_note = decision.note.strip() if decision.note else None
    if registration_share is not None:
        registration_share.cashier_id = cashier.id
        registration_share.cashier_reviewed_at = now
        registration_share.cash_credited_at = (
            now if decision.status == "received" else None
        )
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to save cashier cash-receipt verification")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save Cashier receipt verification",
        ) from exc
    return PaymentVerificationOut(
        application_code=application.application_code,
        payment_status=application.payment_status,
        application_status=application.application_status,
        payment_review_note=application.cashier_review_note,
        **_registration_share_response_fields(db, application),
        workflow_audit=_workflow_audit_out(db, application),
    )


async def list_pending_cash_accountant_applications(
    db: Session,
    accountant: User,
) -> list[PendingCashApplicationOut]:
    branch = _branch_accountant_branch(db, accountant)
    applications = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.branch_office_id == branch.id,
            MemberApplication.payment_method == "cash",
            MemberApplication.payment_status == "cash_received",
        )
        .order_by(MemberApplication.created_at)
        .all()
    )
    return [
        await _cash_application_out(db, application)
        for application in applications
    ]


def verify_member_application_cash(
    db: Session,
    application_code: str,
    decision: CashAccountantDecision,
    accountant: User,
) -> PaymentVerificationOut:
    branch = _branch_accountant_branch(db, accountant)
    application = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.application_code == application_code,
            MemberApplication.branch_office_id == branch.id,
            MemberApplication.payment_method == "cash",
        )
        .with_for_update()
        .first()
    )
    if not application:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cash member application not found")
    if application.payment_status != "cash_received":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Application is not awaiting Branch Accountant cash approval",
        )
    if application.cash_received_by_user_id == accountant.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The staff member who received the cash cannot approve the cash application",
        )

    now = datetime.utcnow()
    if decision.status == "approved":
        application.payment_status = "cash_approved"
        application.application_status = "approval_pending"
    application.payment_reviewed_by = accountant.id
    application.payment_reviewed_at = now
    application.payment_review_note = decision.note.strip() if decision.note else None
    registration_share = get_initial_registration_share(
        db,
        application,
        for_update=True,
    )
    if registration_share is not None:
        registration_share.branch_accountant_id = accountant.id
        registration_share.branch_accountant_verified_at = now
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Failed to save Branch Accountant cash approval")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save Branch Accountant cash approval",
        ) from exc
    return PaymentVerificationOut(
        application_code=application.application_code,
        payment_status=application.payment_status,
        application_status=application.application_status,
        payment_review_note=application.payment_review_note,
        **_registration_share_response_fields(db, application),
        workflow_audit=_workflow_audit_out(db, application),
    )
