import logging
from uuid import uuid4

from fastapi import HTTPException, status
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
from app.models.office import Office
from app.models.role import Role
from app.models.savings_scheme import SavingsScheme
from app.models.user import User
from app.schemas.account_application import (
    AccountApplicationCreate,
    AccountApplicationOut,
    AccountApplicationSubmitterOut,
)

logger = logging.getLogger(__name__)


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
            "Your account must be assigned to an active branch to register an account",
        )
    return branch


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


def _create_application(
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
) -> AccountApplicationOut:
    cipher, _ = aadhaar_cipher()
    submitter = _submitter_out(db, staff)
    application = application_model(
        application_code=f"{code_prefix}-{uuid4().hex.upper()}",
        member_application_id=member.id,
        scheme_id=scheme.id,
        deposit_amount=data.deposit_amount,
        nominee_name=data.nominee_name,
        nominee_relationship=data.nominee_relationship,
        nominee_date_of_birth=data.nominee_date_of_birth,
        nominee_aadhaar_encrypted=cipher.encrypt(
            data.nominee_aadhaar_number.encode()
        ).decode(),
        nominee_aadhaar_last4=data.nominee_aadhaar_number[-4:],
        branch_office_id=branch.id,
        submitted_by=staff.id,
        application_status="pending",
    )
    db.add(application)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Could not create a unique account application; please retry",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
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
        nominee_name=application.nominee_name,
        nominee_relationship=application.nominee_relationship,
        nominee_date_of_birth=application.nominee_date_of_birth,
        nominee_aadhaar_last4=application.nominee_aadhaar_last4,
        submitted_by=submitter,
        application_status=application.application_status,
        created_at=application.created_at,
    )


def create_savings_account_application(
    db: Session,
    data: AccountApplicationCreate,
    staff: User,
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
    return _create_application(
        db,
        data,
        staff,
        branch,
        member,
        scheme,
        SavingsAccountApplication,
        "savings",
        "SAV",
    )


def create_fixed_deposit_account_application(
    db: Session,
    data: AccountApplicationCreate,
    staff: User,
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
    return _create_application(
        db,
        data,
        staff,
        branch,
        member,
        scheme,
        FixedDepositAccountApplication,
        "fixed_deposit",
        "FD",
    )
