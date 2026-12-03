import logging
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.core.pii import aadhaar_cipher
from app.models.account_application import (
    FixedDepositAccountApplication,
    SavingsAccountApplication,
)
from app.models.deposit_scheme import DepositScheme
from app.models.employee import Employee
from app.models.member_application import MemberApplication
from app.models.member_registration_settings import MemberRegistrationSettings
from app.models.office import Office
from app.models.role import Role
from app.models.savings_scheme import SavingsScheme
from app.models.user import User
from app.schemas.account_application import (
    AccountApplicationCreate,
    AccountApplicationOut,
    AccountApplicationSubmitterOut,
)
from app.services.object_storage_service import (
    create_private_download_url,
    delete_private_objects,
    read_image_upload,
    upload_image_data,
)

logger = logging.getLogger(__name__)


async def _cleanup_uploaded_objects(object_keys: list[str]) -> None:
    try:
        await delete_private_objects(object_keys)
    except HTTPException:
        logger.exception("Could not clean up uploaded account-application documents")


def _submitter_out(
    db: Session,
    staff: User,
) -> AccountApplicationSubmitterOut:
    role = db.get(Role, staff.role_id)
    if not role:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Submitting staff role not found",
        )
    employee = db.get(Employee, staff.employee_id) if staff.employee_id else None
    return AccountApplicationSubmitterOut(
        name=staff.full_name,
        role=role.name,
        role_code=role.code,
        staff_code=employee.employee_code if employee else staff.username,
    )


def _branch_for_staff(db: Session, staff: User) -> Office:
    branch = db.get(Office, staff.office_id)
    if (
        not branch
        or branch.office_type != "branch"
        or not is_office_active(db, branch.id)
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to an active branch to access account applications",
        )
    return branch


async def _list_pending_applications(
    db: Session,
    staff: User,
    application_model: type[SavingsAccountApplication]
    | type[FixedDepositAccountApplication],
    scheme_model: type[SavingsScheme] | type[DepositScheme],
    account_type: str,
    payment_method: str | None = None,
) -> list[AccountApplicationOut]:
    branch = _branch_for_staff(db, staff)
    query = db.query(application_model).filter(
        application_model.branch_office_id == branch.id,
        application_model.application_status == "pending",
    )
    if payment_method is not None:
        query = query.filter(application_model.payment_method == payment_method)
    applications = query.order_by(application_model.created_at).all()
    results = []
    for application in applications:
        member = db.get(MemberApplication, application.member_application_id)
        scheme = db.get(scheme_model, application.scheme_id)
        submitter = db.get(User, application.submitted_by)
        if not member or not member.member_code or not scheme or not submitter:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Pending account application has incomplete related records",
            )
        results.append(
            AccountApplicationOut(
                application_code=application.application_code,
                account_type=account_type,
                member_code=member.member_code,
                member_name=member.full_name,
                scheme_code=scheme.code,
                scheme_name=scheme.name,
                deposit_amount=application.deposit_amount,
                payment_method=application.payment_method,
                payment_transaction_id=application.payment_transaction_id,
                payment_screenshot_attached=application.payment_proof_key is not None,
                payment_screenshot_url=(
                    await create_private_download_url(application.payment_proof_key)
                    if application.payment_proof_key
                    else None
                ),
                nominee_name=application.nominee_name,
                nominee_relationship=application.nominee_relationship,
                nominee_date_of_birth=application.nominee_date_of_birth,
                nominee_aadhaar_last4=application.nominee_aadhaar_last4,
                submitted_by=_submitter_out(db, submitter),
                application_status=application.application_status,
                created_at=application.created_at,
            )
        )
    return results


async def list_pending_savings_account_applications(
    db: Session,
    staff: User,
) -> list[AccountApplicationOut]:
    return await _list_pending_applications(
        db,
        staff,
        SavingsAccountApplication,
        SavingsScheme,
        "savings",
    )


async def list_pending_fixed_deposit_account_applications(
    db: Session,
    staff: User,
) -> list[AccountApplicationOut]:
    return await _list_pending_applications(
        db,
        staff,
        FixedDepositAccountApplication,
        DepositScheme,
        "fixed_deposit",
    )


async def list_cash_pending_savings_account_applications(
    db: Session,
    cashier: User,
) -> list[AccountApplicationOut]:
    return await _list_pending_applications(
        db,
        cashier,
        SavingsAccountApplication,
        SavingsScheme,
        "savings",
        "cash",
    )


async def list_cash_pending_fixed_deposit_account_applications(
    db: Session,
    cashier: User,
) -> list[AccountApplicationOut]:
    return await _list_pending_applications(
        db,
        cashier,
        FixedDepositAccountApplication,
        DepositScheme,
        "fixed_deposit",
        "cash",
    )


async def list_online_pending_savings_account_applications(
    db: Session,
    accountant: User,
) -> list[AccountApplicationOut]:
    return await _list_pending_applications(
        db,
        accountant,
        SavingsAccountApplication,
        SavingsScheme,
        "savings",
        "online",
    )


async def list_online_pending_fixed_deposit_account_applications(
    db: Session,
    accountant: User,
) -> list[AccountApplicationOut]:
    return await _list_pending_applications(
        db,
        accountant,
        FixedDepositAccountApplication,
        DepositScheme,
        "fixed_deposit",
        "online",
    )


def _approved_member(
    db: Session,
    member_code: str,
    branch_id: int,
) -> MemberApplication:
    member = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.member_code == member_code,
            MemberApplication.branch_office_id == branch_id,
            MemberApplication.application_status == "approved",
        )
        .with_for_update()
        .first()
    )
    if not member:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Approved member was not found in your branch",
        )
    return member


async def _create_application(
    db: Session,
    data: AccountApplicationCreate,
    staff: User,
    branch: Office,
    member: MemberApplication,
    scheme: SavingsScheme | DepositScheme,
    application_model: type[SavingsAccountApplication]
    | type[FixedDepositAccountApplication],
    account_type: str,
    code_prefix: str,
    payment_screenshot: UploadFile | None,
) -> AccountApplicationOut:
    if data.payment_method == "online":
        if not data.payment_transaction_id or payment_screenshot is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Online payment requires a UPI transaction ID and payment receipt screenshot",
            )
        settings = db.get(MemberRegistrationSettings, 1)
        if not settings or not settings.qr_image_url:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Online payment QR code has not been configured",
            )
    elif data.payment_transaction_id or payment_screenshot is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "UPI transaction ID and payment screenshot are only accepted for online payments",
        )

    cipher = aadhaar_cipher()[0] if data.nominee_aadhaar_number else None
    submitter = _submitter_out(db, staff)
    uploaded_keys: list[str] = []
    payment_proof_key = None
    payment_screenshot_url = None
    if payment_screenshot is not None:
        image_data, content_type, extension = await read_image_upload(payment_screenshot)
        payment_proof_key, _ = await upload_image_data(
            image_data,
            content_type,
            extension,
            f"account-applications/payments/{code_prefix.lower()}",
        )
        uploaded_keys.append(payment_proof_key)
        try:
            payment_screenshot_url = await create_private_download_url(
                payment_proof_key
            )
        except HTTPException:
            await _cleanup_uploaded_objects(uploaded_keys)
            raise

    application = application_model(
        application_code=f"{code_prefix}-{uuid4().hex.upper()}",
        member_application_id=member.id,
        scheme_id=scheme.id,
        deposit_amount=data.deposit_amount,
        payment_method=data.payment_method,
        payment_transaction_id=data.payment_transaction_id,
        payment_proof_key=payment_proof_key,
        nominee_name=data.nominee_name,
        nominee_relationship=data.nominee_relationship,
        nominee_date_of_birth=data.nominee_date_of_birth,
        nominee_aadhaar_encrypted=(
            cipher.encrypt(data.nominee_aadhaar_number.encode()).decode()
            if cipher and data.nominee_aadhaar_number
            else None
        ),
        nominee_aadhaar_last4=(
            data.nominee_aadhaar_number[-4:]
            if data.nominee_aadhaar_number
            else None
        ),
        branch_office_id=branch.id,
        submitted_by=staff.id,
        application_status="pending",
    )
    db.add(application)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        await _cleanup_uploaded_objects(uploaded_keys)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Could not create a unique account application; please retry",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        await _cleanup_uploaded_objects(uploaded_keys)
        logger.exception("Failed to save %s account application", account_type)
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save account application",
        ) from exc
    db.refresh(application)
    return AccountApplicationOut(
        application_code=application.application_code,
        account_type=account_type,
        member_code=member.member_code,
        member_name=member.full_name,
        scheme_code=scheme.code,
        scheme_name=scheme.name,
        deposit_amount=application.deposit_amount,
        payment_method=application.payment_method,
        payment_transaction_id=application.payment_transaction_id,
        payment_screenshot_attached=application.payment_proof_key is not None,
        payment_screenshot_url=payment_screenshot_url,
        nominee_name=application.nominee_name,
        nominee_relationship=application.nominee_relationship,
        nominee_date_of_birth=application.nominee_date_of_birth,
        nominee_aadhaar_last4=application.nominee_aadhaar_last4,
        submitted_by=submitter,
        application_status=application.application_status,
        created_at=application.created_at,
    )


async def create_savings_account_application(
    db: Session,
    data: AccountApplicationCreate,
    staff: User,
    payment_screenshot: UploadFile | None,
) -> AccountApplicationOut:
    branch = _branch_for_staff(db, staff)
    member = _approved_member(db, data.member_code, branch.id)
    scheme = (
        db.query(SavingsScheme)
        .filter(SavingsScheme.code == data.scheme_code)
        .first()
    )
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Savings scheme not found")
    if scheme.status != "active":
        raise HTTPException(status.HTTP_409_CONFLICT, "Savings scheme is not active")
    minimum_amount = max(
        scheme.min_opening_balance,
        scheme.minimum_maintained_balance,
    )
    if data.deposit_amount < minimum_amount:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Deposit amount must be at least {minimum_amount} for savings scheme {scheme.code}",
        )
    return await _create_application(
        db,
        data,
        staff,
        branch,
        member,
        scheme,
        SavingsAccountApplication,
        "savings",
        "SAV",
        payment_screenshot,
    )


async def create_fixed_deposit_account_application(
    db: Session,
    data: AccountApplicationCreate,
    staff: User,
    payment_screenshot: UploadFile | None,
) -> AccountApplicationOut:
    branch = _branch_for_staff(db, staff)
    member = _approved_member(db, data.member_code, branch.id)
    scheme = (
        db.query(DepositScheme)
        .filter(DepositScheme.code == data.scheme_code)
        .first()
    )
    if not scheme:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Fixed-deposit scheme not found")
    if scheme.status != "active":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Fixed-deposit scheme is not active",
        )
    if data.deposit_amount < scheme.min_amount or data.deposit_amount > scheme.max_amount:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Deposit amount for scheme {scheme.code} must be between "
            f"{scheme.min_amount} and {scheme.max_amount}",
        )
    return await _create_application(
        db,
        data,
        staff,
        branch,
        member,
        scheme,
        FixedDepositAccountApplication,
        "fixed_deposit",
        "FD",
        payment_screenshot,
    )
