import logging
from dataclasses import dataclass
from datetime import date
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
from app.models.savings_account import SavingsAccount
from app.models.savings_scheme import SavingsScheme
from app.models.user import User
from app.schemas.account_application import (
    AccountApplicationCreate,
    AccountApplicationOut,
    AccountApplicationSubmitterOut,
    FixedDepositApplicationCreate,
    FixedDepositMemberNomineeOut,
)
from app.services.object_storage_service import (
    create_private_download_url,
    delete_private_objects,
    read_image_upload,
    upload_image_data,
)
from app.services.fixed_deposit_savings_transfer_service import (
    source_account_for_submission,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class _FixedDepositNominee:
    name: str | None = None
    relationship: str | None = None
    date_of_birth: date | None = None
    aadhaar_encrypted: str | None = None
    aadhaar_last4: str | None = None
    aadhaar_front_key: str | None = None
    aadhaar_back_key: str | None = None
    pan_encrypted: str | None = None
    pan_last4: str | None = None


async def _cleanup_uploaded_objects(object_keys: list[str]) -> None:
    try:
        await delete_private_objects(object_keys)
    except HTTPException:
        logger.exception("Could not clean up uploaded account-application documents")


def _validate_payment_details(
    db: Session,
    data: AccountApplicationCreate | FixedDepositApplicationCreate,
    payment_screenshot: UploadFile | None,
) -> None:
    if data.payment_method == "savings_transfer":
        if not isinstance(data, FixedDepositApplicationCreate):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Savings-to-FD transfer is only available for Fixed Deposit applications",
            )
        if not data.savings_account_number:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Savings account number is required for a Savings-to-FD transfer",
            )
        if data.payment_transaction_id or payment_screenshot is not None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Online payment details are not accepted for a Savings-to-FD transfer",
            )
        return
    if data.payment_method == "online":
        if not data.payment_transaction_id or payment_screenshot is None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Online payment requires a UTR/transaction ID and payment proof screenshot",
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
            "UTR/transaction ID and payment proof are only accepted for online payments",
        )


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
        source_savings_account = (
            db.get(SavingsAccount, application.source_savings_account_id)
            if getattr(application, "source_savings_account_id", None)
            else None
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
                savings_account_number=(
                    source_savings_account.account_number
                    if source_savings_account
                    else None
                ),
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
                nominee_aadhaar_front_url=(
                    await create_private_download_url(application.nominee_aadhaar_front_key)
                    if getattr(application, "nominee_aadhaar_front_key", None)
                    else None
                ),
                nominee_aadhaar_back_url=(
                    await create_private_download_url(application.nominee_aadhaar_back_key)
                    if getattr(application, "nominee_aadhaar_back_key", None)
                    else None
                ),
                nominee_pan_last4=getattr(application, "nominee_pan_last4", None),
                interest_payout_frequency=(
                    getattr(scheme, "interest_payout_frequency", None)
                    if account_type == "fixed_deposit"
                    else None
                ),
                auto_renewal_requested=(
                    getattr(application, "auto_renewal_requested", None)
                    if account_type == "fixed_deposit"
                    else None
                ),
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


async def get_fixed_deposit_member_nominee(
    db: Session,
    staff: User,
    member_code: str,
) -> FixedDepositMemberNomineeOut:
    branch = _branch_for_staff(db, staff)
    member = _approved_member(db, member_code.strip().upper(), branch.id)
    nominee_available = all(
        (
            member.nominee_name,
            member.nominee_relationship,
            member.nominee_date_of_birth,
            member.nominee_aadhaar_encrypted,
            member.nominee_aadhaar_last4,
            member.nominee_aadhaar_front_key,
            member.nominee_aadhaar_back_key,
        )
    )
    return FixedDepositMemberNomineeOut(
        member_code=member.member_code or member_code.strip().upper(),
        nominee_available=nominee_available,
        nominee_name=member.nominee_name,
        nominee_relationship=member.nominee_relationship,
        nominee_date_of_birth=member.nominee_date_of_birth,
        nominee_aadhaar_last4=member.nominee_aadhaar_last4,
        nominee_aadhaar_front_url=(
            await create_private_download_url(member.nominee_aadhaar_front_key)
            if member.nominee_aadhaar_front_key
            else None
        ),
        nominee_aadhaar_back_url=(
            await create_private_download_url(member.nominee_aadhaar_back_key)
            if member.nominee_aadhaar_back_key
            else None
        ),
        nominee_pan_last4=member.nominee_pan_last4,
    )


async def _prepare_fixed_deposit_nominee(
    data: FixedDepositApplicationCreate,
    member: MemberApplication,
    scheme: DepositScheme,
    nominee_aadhaar_front: UploadFile | None,
    nominee_aadhaar_back: UploadFile | None,
) -> tuple[_FixedDepositNominee | None, list[str]]:
    has_nominee_input = any(
        (
            data.nominee_name,
            data.nominee_relationship,
            data.nominee_date_of_birth,
            data.nominee_aadhaar_number,
            data.nominee_pan_number,
            nominee_aadhaar_front,
            nominee_aadhaar_back,
        )
    )
    if not scheme.nominee_facility:
        if data.nominee_source is not None or has_nominee_input:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "The selected FD scheme does not include nominee facility",
            )
        return None, []

    if data.nominee_source == "existing":
        if nominee_aadhaar_front is not None or nominee_aadhaar_back is not None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Do not upload new Aadhaar images when using the registered nominee",
            )
        if not all(
            (
                member.nominee_name,
                member.nominee_relationship,
                member.nominee_date_of_birth,
                member.nominee_aadhaar_encrypted,
                member.nominee_aadhaar_last4,
                member.nominee_aadhaar_front_key,
                member.nominee_aadhaar_back_key,
            )
        ):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "The member has no complete registered nominee; submit a new nominee",
            )
        return (
            _FixedDepositNominee(
                name=member.nominee_name,
                relationship=member.nominee_relationship,
                date_of_birth=member.nominee_date_of_birth,
                aadhaar_encrypted=member.nominee_aadhaar_encrypted,
                aadhaar_last4=member.nominee_aadhaar_last4,
                aadhaar_front_key=member.nominee_aadhaar_front_key,
                aadhaar_back_key=member.nominee_aadhaar_back_key,
                pan_encrypted=member.nominee_pan_encrypted,
                pan_last4=member.nominee_pan_last4,
            ),
            [],
        )

    if data.nominee_source != "new":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Choose the registered nominee or provide a new nominee",
        )
    if nominee_aadhaar_front is None or nominee_aadhaar_back is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "New nominee requires Aadhaar front and back images",
        )
    if not all(
        (
            data.nominee_name,
            data.nominee_relationship,
            data.nominee_date_of_birth,
            data.nominee_aadhaar_number,
        )
    ):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "New nominee requires name, relationship, date of birth, and Aadhaar number",
        )

    cipher = aadhaar_cipher()[0]
    encrypted_aadhaar = cipher.encrypt(
        data.nominee_aadhaar_number.encode()
    ).decode()
    encrypted_pan = (
        cipher.encrypt(data.nominee_pan_number.encode()).decode()
        if data.nominee_pan_number
        else None
    )
    uploaded_keys: list[str] = []
    try:
        front_data = await read_image_upload(nominee_aadhaar_front)
        back_data = await read_image_upload(nominee_aadhaar_back)
        front_key, _ = await upload_image_data(
            front_data[0],
            front_data[1],
            front_data[2],
            "account-applications/fd-nominee/aadhaar-front",
        )
        uploaded_keys.append(front_key)
        back_key, _ = await upload_image_data(
            back_data[0],
            back_data[1],
            back_data[2],
            "account-applications/fd-nominee/aadhaar-back",
        )
        uploaded_keys.append(back_key)
    except HTTPException:
        await _cleanup_uploaded_objects(uploaded_keys)
        raise

    return (
        _FixedDepositNominee(
            name=data.nominee_name,
            relationship=data.nominee_relationship,
            date_of_birth=data.nominee_date_of_birth,
            aadhaar_encrypted=encrypted_aadhaar,
            aadhaar_last4=data.nominee_aadhaar_number[-4:],
            aadhaar_front_key=front_key,
            aadhaar_back_key=back_key,
            pan_encrypted=encrypted_pan,
            pan_last4=data.nominee_pan_number[-4:] if data.nominee_pan_number else None,
        ),
        uploaded_keys,
    )


async def _create_application(
    db: Session,
    data: AccountApplicationCreate | FixedDepositApplicationCreate,
    staff: User,
    branch: Office,
    member: MemberApplication,
    scheme: SavingsScheme | DepositScheme,
    application_model: type[SavingsAccountApplication]
    | type[FixedDepositAccountApplication],
    account_type: str,
    code_prefix: str,
    payment_screenshot: UploadFile | None,
    fd_nominee: _FixedDepositNominee | None = None,
    auto_renewal_requested: bool = False,
    preuploaded_keys: list[str] | None = None,
    submitter_out: AccountApplicationSubmitterOut | None = None,
    source_savings_account_id: int | None = None,
) -> AccountApplicationOut:
    uploaded_keys = list(preuploaded_keys or [])
    try:
        _validate_payment_details(db, data, payment_screenshot)
    except HTTPException:
        await _cleanup_uploaded_objects(uploaded_keys)
        raise
    submitter = submitter_out or _submitter_out(db, staff)
    payment_proof_key = None
    payment_screenshot_url = None
    nominee_front_url = None
    nominee_back_url = None
    if payment_screenshot is not None:
        try:
            image_data, content_type, extension = await read_image_upload(
                payment_screenshot
            )
            payment_proof_key, _ = await upload_image_data(
                image_data,
                content_type,
                extension,
                f"account-applications/payments/{code_prefix.lower()}",
            )
            uploaded_keys.append(payment_proof_key)
            payment_screenshot_url = await create_private_download_url(
                payment_proof_key
            )
        except HTTPException:
            await _cleanup_uploaded_objects(uploaded_keys)
            raise

    if account_type == "fixed_deposit" and fd_nominee is not None:
        try:
            nominee_front_url = (
                await create_private_download_url(fd_nominee.aadhaar_front_key)
                if fd_nominee.aadhaar_front_key
                else None
            )
            nominee_back_url = (
                await create_private_download_url(fd_nominee.aadhaar_back_key)
                if fd_nominee.aadhaar_back_key
                else None
            )
        except HTTPException:
            await _cleanup_uploaded_objects(uploaded_keys)
            raise

    cipher = (
        aadhaar_cipher()[0]
        if account_type == "savings" and data.nominee_aadhaar_number
        else None
    )
    if account_type == "fixed_deposit":
        nominee_details = fd_nominee or _FixedDepositNominee()
    else:
        nominee_details = _FixedDepositNominee(
            name=data.nominee_name,
            relationship=data.nominee_relationship,
            date_of_birth=data.nominee_date_of_birth,
            aadhaar_encrypted=(
                cipher.encrypt(data.nominee_aadhaar_number.encode()).decode()
                if cipher and data.nominee_aadhaar_number
                else None
            ),
            aadhaar_last4=(
                data.nominee_aadhaar_number[-4:]
                if data.nominee_aadhaar_number
                else None
            ),
        )

    application = application_model(
        application_code=f"{code_prefix}-{uuid4().hex.upper()}",
        member_application_id=member.id,
        scheme_id=scheme.id,
        deposit_amount=data.deposit_amount,
        payment_method=data.payment_method,
        payment_transaction_id=data.payment_transaction_id,
        payment_proof_key=payment_proof_key,
        nominee_name=nominee_details.name,
        nominee_relationship=nominee_details.relationship,
        nominee_date_of_birth=nominee_details.date_of_birth,
        nominee_aadhaar_encrypted=nominee_details.aadhaar_encrypted,
        nominee_aadhaar_last4=nominee_details.aadhaar_last4,
        branch_office_id=branch.id,
        submitted_by=staff.id,
        application_status="pending",
    )
    if isinstance(application, FixedDepositAccountApplication):
        application.nominee_aadhaar_front_key = nominee_details.aadhaar_front_key
        application.nominee_aadhaar_back_key = nominee_details.aadhaar_back_key
        application.nominee_pan_encrypted = nominee_details.pan_encrypted
        application.nominee_pan_last4 = nominee_details.pan_last4
        application.auto_renewal_requested = auto_renewal_requested
        application.source_savings_account_id = source_savings_account_id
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
        savings_account_number=(
            data.savings_account_number
            if isinstance(data, FixedDepositApplicationCreate)
            else None
        ),
        payment_screenshot_attached=application.payment_proof_key is not None,
        payment_screenshot_url=payment_screenshot_url,
        nominee_name=application.nominee_name,
        nominee_relationship=application.nominee_relationship,
        nominee_date_of_birth=application.nominee_date_of_birth,
        nominee_aadhaar_last4=application.nominee_aadhaar_last4,
        nominee_aadhaar_front_url=nominee_front_url,
        nominee_aadhaar_back_url=nominee_back_url,
        nominee_pan_last4=getattr(application, "nominee_pan_last4", None),
        interest_payout_frequency=(
            getattr(scheme, "interest_payout_frequency", None)
            if account_type == "fixed_deposit"
            else None
        ),
        auto_renewal_requested=(
            getattr(application, "auto_renewal_requested", None)
            if account_type == "fixed_deposit"
            else None
        ),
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
    data: FixedDepositApplicationCreate,
    staff: User,
    payment_screenshot: UploadFile | None,
    nominee_aadhaar_front: UploadFile | None = None,
    nominee_aadhaar_back: UploadFile | None = None,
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
    if data.auto_renewal_requested and not scheme.auto_renewal_allowed:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Auto renewal is not available for the selected FD scheme",
        )
    _validate_payment_details(db, data, payment_screenshot)
    source_savings_account_id = None
    if data.payment_method == "savings_transfer":
        source_account, source_scheme = source_account_for_submission(
            db,
            data.savings_account_number or "",
            member,
            branch,
        )
        available_balance = (
            source_account.balance - source_scheme.minimum_maintained_balance
        )
        if available_balance < data.deposit_amount:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Source Savings account has insufficient available balance for this FD transfer",
            )
        source_savings_account_id = source_account.id
    submitter = _submitter_out(db, staff)
    nominee, uploaded_keys = await _prepare_fixed_deposit_nominee(
        data,
        member,
        scheme,
        nominee_aadhaar_front,
        nominee_aadhaar_back,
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
        fd_nominee=nominee,
        auto_renewal_requested=data.auto_renewal_requested,
        preuploaded_keys=uploaded_keys,
        submitter_out=submitter,
        source_savings_account_id=source_savings_account_id,
    )
