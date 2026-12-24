import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hmac import compare_digest

from fastapi import HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.core.security import hash_password, verify_password
from app.models.account_application import (
    FixedDepositAccountApplication,
    SavingsAccountApplication,
)
from app.models.branch_cash_day import BranchCashTransaction
from app.models.deposit_scheme import DepositScheme
from app.models.fixed_deposit_account import FixedDepositAccount
from app.models.fixed_deposit_savings_transfer import (
    FixedDepositSavingsTransfer,
)
from app.models.member_application import MemberApplication
from app.models.member_login import MemberLogin
from app.models.office import Office
from app.models.role import Role
from app.models.savings_account import SavingsAccount, SavingsAccountTransaction
from app.models.savings_scheme import SavingsScheme
from app.models.share import Share
from app.models.user import User
from app.schemas.member_auth import (
    MemberActivationCodeOut,
    MemberCurrentStatusOut,
    MemberFixedDepositAccountDetailsOut,
    MemberPasswordReset,
    MemberPasswordResetCodeOut,
    MemberPasswordResetOut,
    MemberPasswordSetup,
    MemberPasswordSetupOut,
    MemberSavingsAccountDetailsOut,
    MemberSavingsTransactionOut,
    MemberProfileOut,
    MemberShareDetailsOut,
    MemberSharesOut,
)
from app.schemas.investment_enrollment import InvestmentEnrollmentOut
from app.services import investment_enrollment_service
from app.services.member_registration_service import (
    _pending_member_numbers,
    _pending_nominee_numbers,
)
from app.services.object_storage_service import create_private_download_url

ACTIVATION_CODE_LIFETIME = timedelta(hours=24)


def _code_hash(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def issue_activation_code(
    db: Session,
    member_code: str,
    issuer: User,
) -> MemberActivationCodeOut:
    role = db.get(Role, issuer.role_id)
    if not role or role.code not in {"BRANCH_MANAGER", "SUPER_ADMIN"}:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Only a Branch Manager can issue activation codes")

    application = (
        db.query(MemberApplication)
        .filter(MemberApplication.member_code == member_code.strip().upper())
        .with_for_update()
        .first()
    )
    if not application:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Member not found")
    if application.application_status != "approved" or not application.member_code:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Activation codes can only be issued to approved members",
        )

    if role.code == "BRANCH_MANAGER":
        branch = db.get(Office, issuer.office_id)
        if (
            not branch
            or branch.office_type != "branch"
            or branch.id != application.branch_office_id
        ):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "You can issue activation codes only for members in your branch",
            )

    login = (
        db.query(MemberLogin)
        .filter(MemberLogin.member_application_id == application.id)
        .with_for_update()
        .first()
    )
    if login and (login.password_hash is not None or login.activated_at is not None):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This member has already set up a login",
        )

    now = datetime.utcnow()
    activation_code = secrets.token_urlsafe(18)
    expires_at = now + ACTIVATION_CODE_LIFETIME
    if login is None:
        login = MemberLogin(member_application_id=application.id)
        db.add(login)
    login.activation_code_hash = _code_hash(activation_code)
    login.activation_expires_at = expires_at
    login.activation_issued_by_user_id = issuer.id
    login.activation_issued_at = now

    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not issue member activation code",
        ) from exc

    return MemberActivationCodeOut(
        member_code=application.member_code,
        activation_code=activation_code,
        expires_at=expires_at.replace(tzinfo=timezone.utc),
    )


def issue_password_reset_code(
    db: Session,
    member_code: str,
    issuer: User,
) -> MemberPasswordResetCodeOut:
    role = db.get(Role, issuer.role_id)
    if not role or role.code not in {"BRANCH_MANAGER", "SUPER_ADMIN"}:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only a Branch Manager can issue member password reset codes",
        )

    application = (
        db.query(MemberApplication)
        .filter(MemberApplication.member_code == member_code.strip().upper())
        .with_for_update()
        .first()
    )
    if (
        not application
        or application.application_status != "approved"
        or not application.member_code
    ):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approved member not found")

    if role.code == "BRANCH_MANAGER":
        branch = db.get(Office, issuer.office_id)
        if (
            not branch
            or branch.office_type != "branch"
            or branch.id != application.branch_office_id
            or not is_office_active(db, branch.id)
        ):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "You can issue reset codes only for approved members in your active branch",
            )

    login = (
        db.query(MemberLogin)
        .filter(MemberLogin.member_application_id == application.id)
        .with_for_update()
        .first()
    )
    if (
        not login
        or login.password_hash is None
        or login.activated_at is None
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This member has not completed first-time password setup",
        )

    now = datetime.utcnow()
    reset_code = secrets.token_urlsafe(18)
    expires_at = now + ACTIVATION_CODE_LIFETIME
    login.activation_code_hash = _code_hash(reset_code)
    login.activation_expires_at = expires_at
    login.activation_issued_by_user_id = issuer.id
    login.activation_issued_at = now

    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not issue member password reset code",
        ) from exc

    return MemberPasswordResetCodeOut(
        member_code=application.member_code,
        reset_code=reset_code,
        expires_at=expires_at.replace(tzinfo=timezone.utc),
    )


def set_member_password(
    db: Session,
    data: MemberPasswordSetup,
) -> MemberPasswordSetupOut:
    application = (
        db.query(MemberApplication)
        .filter(MemberApplication.member_code == data.member_code)
        .first()
    )
    if (
        not application
        or application.application_status != "approved"
        or not application.member_code
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Invalid activation details or member is not eligible",
        )

    login = (
        db.query(MemberLogin)
        .filter(MemberLogin.member_application_id == application.id)
        .with_for_update()
        .first()
    )
    now = datetime.utcnow()
    supplied_hash = _code_hash(data.activation_code)
    if (
        not login
        or login.password_hash is not None
        or login.activation_code_hash is None
        or login.activation_expires_at is None
        or login.activation_expires_at <= now
        or not compare_digest(login.activation_code_hash, supplied_hash)
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Invalid activation details or member is not eligible",
        )

    password_hash = hash_password(data.password)
    try:
        updated = (
            db.query(MemberLogin)
            .filter(
                MemberLogin.id == login.id,
                MemberLogin.password_hash.is_(None),
                MemberLogin.activation_code_hash == supplied_hash,
                MemberLogin.activation_expires_at > now,
            )
            .update(
                {
                    MemberLogin.password_hash: password_hash,
                    MemberLogin.activation_code_hash: None,
                    MemberLogin.activation_expires_at: None,
                    MemberLogin.activated_at: now,
                    MemberLogin.updated_at: now,
                },
                synchronize_session=False,
            )
        )
        if updated != 1:
            db.rollback()
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Invalid activation details or member is not eligible",
            )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not set member password",
        ) from exc

    return MemberPasswordSetupOut(
        message="Password set successfully. Sign in using your member code and password.",
        member_code=application.member_code,
    )


def reset_member_password(
    db: Session,
    data: MemberPasswordReset,
) -> MemberPasswordResetOut:
    application = (
        db.query(MemberApplication)
        .filter(MemberApplication.member_code == data.member_code)
        .first()
    )
    if (
        not application
        or application.application_status != "approved"
        or not application.member_code
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Invalid reset details or member is not eligible",
        )

    login = (
        db.query(MemberLogin)
        .filter(MemberLogin.member_application_id == application.id)
        .with_for_update()
        .first()
    )
    now = datetime.utcnow()
    supplied_hash = _code_hash(data.reset_code)
    if (
        not login
        or login.password_hash is None
        or login.activated_at is None
        or login.activation_code_hash is None
        or login.activation_expires_at is None
        or login.activation_expires_at <= now
        or not compare_digest(login.activation_code_hash, supplied_hash)
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Invalid or expired reset code",
        )

    password_hash = hash_password(data.password)
    try:
        updated = (
            db.query(MemberLogin)
            .filter(
                MemberLogin.id == login.id,
                MemberLogin.password_hash.isnot(None),
                MemberLogin.activated_at.isnot(None),
                MemberLogin.activation_code_hash == supplied_hash,
                MemberLogin.activation_expires_at > now,
            )
            .update(
                {
                    MemberLogin.password_hash: password_hash,
                    MemberLogin.activation_code_hash: None,
                    MemberLogin.activation_expires_at: None,
                    MemberLogin.updated_at: now,
                },
                synchronize_session=False,
            )
        )
        if updated != 1:
            db.rollback()
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                "Invalid or expired reset code",
            )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not reset member password",
        ) from exc

    return MemberPasswordResetOut(
        message="Password reset successfully. Sign in using your member code and new password.",
        member_code=application.member_code,
    )


def authenticate_member(
    db: Session,
    member_code: str,
    password: str,
) -> tuple[MemberLogin, MemberApplication] | None:
    result = (
        db.query(MemberLogin, MemberApplication)
        .join(
            MemberApplication,
            MemberApplication.id == MemberLogin.member_application_id,
        )
        .filter(MemberApplication.member_code == member_code.strip().upper())
        .first()
    )
    if not result:
        return None

    login, application = result
    if (
        application.application_status != "approved"
        or login.password_hash is None
        or login.activated_at is None
        or not verify_password(password, login.password_hash)
    ):
        return None
    return login, application


def member_status_out(application: MemberApplication) -> MemberCurrentStatusOut:
    if not application.member_code:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Approved member has no member code",
        )
    return MemberCurrentStatusOut(
        member_code=application.member_code,
        full_name=application.full_name,
        phone=application.phone,
        application_status=application.application_status,
        payment_status=application.payment_status,
        approved_at=application.approved_at,
    )


async def member_profile_out(
    db: Session,
    application: MemberApplication,
) -> MemberProfileOut:
    if not application.member_code:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Approved member has no member code",
        )
    aadhaar_number, pan_number, pan_last4 = _pending_member_numbers(application)
    (
        nominee_aadhaar_number,
        nominee_pan_number,
        nominee_pan_last4,
    ) = _pending_nominee_numbers(application)
    return MemberProfileOut(
        application_code=application.application_code,
        member_code=application.member_code,
        full_name=application.full_name,
        date_of_birth=application.date_of_birth,
        phone=application.phone,
        email=application.email,
        address=application.address,
        referral_code=application.referral_code,
        aadhaar_number=aadhaar_number,
        aadhaar_last4=application.aadhaar_last4,
        pan_number=pan_number,
        pan_last4=pan_last4,
        aadhaar_front_url=await create_private_download_url(
            application.aadhaar_front_key
        ),
        aadhaar_back_url=await create_private_download_url(
            application.aadhaar_back_key
        ),
        member_photo_url=(
            await create_private_download_url(application.member_photo_key)
            if application.member_photo_key
            else None
        ),
        member_signature_url=(
            await create_private_download_url(application.member_signature_key)
            if application.member_signature_key
            else None
        ),
        nominee_name=application.nominee_name,
        nominee_relationship=application.nominee_relationship,
        nominee_phone=application.nominee_phone,
        nominee_date_of_birth=application.nominee_date_of_birth,
        nominee_aadhaar_number=nominee_aadhaar_number,
        nominee_aadhaar_last4=application.nominee_aadhaar_last4,
        nominee_pan_number=nominee_pan_number,
        nominee_aadhaar_front_url=(
            await create_private_download_url(application.nominee_aadhaar_front_key)
            if application.nominee_aadhaar_front_key
            else None
        ),
        nominee_aadhaar_back_url=(
            await create_private_download_url(application.nominee_aadhaar_back_key)
            if application.nominee_aadhaar_back_key
            else None
        ),
        nominee_pan_last4=nominee_pan_last4,
        payment_method=application.payment_method,
        payment_status=application.payment_status,
        payment_transaction_id=application.payment_transaction_id,
        payment_screenshot_url=(
            await create_private_download_url(application.payment_proof_key)
            if application.payment_proof_key
            else None
        ),
        membership_fee=application.membership_fee,
        application_status=application.application_status,
        approved_at=application.approved_at,
        created_at=application.created_at,
    )


async def member_savings_accounts_out(
    db: Session,
    application: MemberApplication,
) -> list[MemberSavingsAccountDetailsOut]:
    rows = (
        db.query(
            SavingsAccount,
            SavingsAccountApplication,
            SavingsScheme,
            Office,
        )
        .join(
            SavingsAccountApplication,
            SavingsAccountApplication.id == SavingsAccount.application_id,
        )
        .join(SavingsScheme, SavingsScheme.id == SavingsAccount.scheme_id)
        .join(Office, Office.id == SavingsAccount.branch_office_id)
        .filter(SavingsAccount.member_application_id == application.id)
        .order_by(SavingsAccount.opened_at.desc(), SavingsAccount.id.desc())
        .all()
    )
    results = []
    for account, savings_application, scheme, branch in rows:
        transactions = (
            db.query(SavingsAccountTransaction)
            .filter(SavingsAccountTransaction.account_id == account.id)
            .order_by(
                SavingsAccountTransaction.created_at,
                SavingsAccountTransaction.id,
            )
            .all()
        )
        cash_transactions = (
            db.query(BranchCashTransaction)
            .filter(
                BranchCashTransaction.savings_account_id == account.id,
                BranchCashTransaction.status == "verified",
                BranchCashTransaction.transaction_type.in_(
                    ("deposit", "withdrawal")
                ),
            )
            .order_by(
                BranchCashTransaction.submitted_at,
                BranchCashTransaction.id,
            )
            .all()
        )
        transaction_history = [
            (
                transaction.created_at,
                transaction.id,
                transaction.transaction_type,
                transaction.amount,
                transaction.balance_after,
                None,
                None,
            )
            for transaction in transactions
        ]
        transaction_history.extend(
            (
                transaction.submitted_at,
                transaction.id,
                transaction.transaction_type,
                transaction.amount,
                transaction.balance_after,
                None,
                None,
            )
            for transaction in cash_transactions
        )
        transfer_rows = (
            db.query(FixedDepositSavingsTransfer, FixedDepositAccount)
            .join(
                FixedDepositAccount,
                FixedDepositAccount.id
                == FixedDepositSavingsTransfer.fixed_deposit_account_id,
            )
            .filter(
                FixedDepositSavingsTransfer.savings_account_id == account.id
            )
            .all()
        )
        for transfer, fixed_deposit_account in transfer_rows:
            fd_application = db.get(
                FixedDepositAccountApplication,
                transfer.application_id,
            )
            if fd_application is None:
                raise HTTPException(
                    status.HTTP_500_INTERNAL_SERVER_ERROR,
                    "Savings-to-FD transfer references a missing application",
                )
            transaction_history.append(
                (
                    transfer.occurred_at,
                    transfer.id,
                    "fixed_deposit_transfer",
                    transfer.amount,
                    transfer.savings_balance_after,
                    fd_application.application_code,
                    fixed_deposit_account.account_number,
                )
            )
        transaction_history.sort(key=lambda item: (item[0], item[1]))
        results.append(
            MemberSavingsAccountDetailsOut(
                application_code=savings_application.application_code,
                scheme_code=scheme.code,
                scheme_name=scheme.name,
                scheme_description=scheme.description,
                account_number=account.account_number,
                opening_deposit=savings_application.deposit_amount,
                account_balance=account.balance,
                application_status=savings_application.application_status,
                opened_at=account.opened_at,
                application_created_at=savings_application.created_at,
                nominee_name=savings_application.nominee_name,
                nominee_relationship=savings_application.nominee_relationship,
                nominee_date_of_birth=savings_application.nominee_date_of_birth,
                nominee_aadhaar_last4=savings_application.nominee_aadhaar_last4,
                payment_method=savings_application.payment_method,
                payment_transaction_id=savings_application.payment_transaction_id,
                payment_proof_url=(
                    await create_private_download_url(
                        savings_application.payment_proof_key
                    )
                    if savings_application.payment_proof_key
                    else None
                ),
                branch_code=branch.code,
                branch_name=branch.name,
                transactions=[
                    MemberSavingsTransactionOut(
                        transaction_type=transaction_type,
                        amount=amount,
                        balance_after=balance_after,
                        created_at=created_at,
                        related_application_code=related_application_code,
                        related_account_number=related_account_number,
                    )
                    for (
                        created_at,
                        _transaction_id,
                        transaction_type,
                        amount,
                        balance_after,
                        related_application_code,
                        related_account_number,
                    ) in transaction_history
                ],
            )
        )
    return results


async def member_fixed_deposit_accounts_out(
    db: Session,
    application: MemberApplication,
) -> list[MemberFixedDepositAccountDetailsOut]:
    rows = (
        db.query(
            FixedDepositAccount,
            FixedDepositAccountApplication,
            DepositScheme,
            Office,
        )
        .join(
            FixedDepositAccountApplication,
            FixedDepositAccountApplication.id == FixedDepositAccount.application_id,
        )
        .join(DepositScheme, DepositScheme.id == FixedDepositAccount.scheme_id)
        .join(Office, Office.id == FixedDepositAccount.branch_office_id)
        .filter(
            FixedDepositAccount.member_application_id == application.id,
            FixedDepositAccountApplication.application_status == "approved",
        )
        .order_by(
            FixedDepositAccount.opened_at.desc(),
            FixedDepositAccount.id.desc(),
        )
        .all()
    )
    results = []
    for account, fd_application, scheme, branch in rows:
        source_savings_account = (
            db.get(SavingsAccount, fd_application.source_savings_account_id)
            if fd_application.source_savings_account_id
            else None
        )
        results.append(
            MemberFixedDepositAccountDetailsOut(
                application_code=fd_application.application_code,
                account_number=account.account_number,
                scheme_code=scheme.code,
                scheme_name=scheme.name,
                scheme_description=scheme.description,
                principal_amount=account.principal_amount,
                term_months=scheme.term_months,
                annual_interest_rate=scheme.annual_interest_rate,
                interest_method=scheme.interest_method,
                interest_payout_frequency=scheme.interest_payout_frequency,
                early_withdrawal_allowed=scheme.early_withdrawal_allowed,
                early_withdrawal_penalty_percent=(
                    scheme.early_withdrawal_penalty_percent
                ),
                auto_renewal_requested=account.auto_renewal_requested,
                auto_renewal_allowed=scheme.auto_renewal_allowed,
                loan_against_deposit_allowed=scheme.loan_against_deposit_allowed,
                application_status=fd_application.application_status,
                payment_status=(
                    "debited_and_credited"
                    if fd_application.payment_method == "savings_transfer"
                    else "completed"
                ),
                opened_at=account.opened_at,
                application_created_at=fd_application.created_at,
                payment_method=fd_application.payment_method,
                payment_transaction_id=fd_application.payment_transaction_id,
                payment_proof_url=(
                    await create_private_download_url(
                        fd_application.payment_proof_key
                    )
                    if fd_application.payment_proof_key
                    else None
                ),
                source_savings_account_number=(
                    source_savings_account.account_number
                    if source_savings_account
                    else None
                ),
                nominee_name=fd_application.nominee_name,
                nominee_relationship=fd_application.nominee_relationship,
                nominee_date_of_birth=fd_application.nominee_date_of_birth,
                nominee_aadhaar_last4=fd_application.nominee_aadhaar_last4,
                nominee_aadhaar_front_url=(
                    await create_private_download_url(
                        fd_application.nominee_aadhaar_front_key
                    )
                    if fd_application.nominee_aadhaar_front_key
                    else None
                ),
                nominee_aadhaar_back_url=(
                    await create_private_download_url(
                        fd_application.nominee_aadhaar_back_key
                    )
                    if fd_application.nominee_aadhaar_back_key
                    else None
                ),
                nominee_pan_last4=fd_application.nominee_pan_last4,
                branch_code=branch.code,
                branch_name=branch.name,
            )
        )
    return results


async def member_shares_out(
    db: Session,
    application: MemberApplication,
) -> MemberSharesOut:
    shares = (
        db.query(Share)
        .filter(Share.member_application_id == application.id)
        .order_by(Share.created_at.desc(), Share.id.desc())
        .all()
    )
    approved_shares = [share for share in shares if share.status == "APPROVED"]
    results = []
    for share in shares:
        results.append(
            MemberShareDetailsOut(
                share_number=share.share_number,
                source_type=share.source_type,
                number_of_shares=share.number_of_shares,
                share_amount=share.share_amount,
                total_amount=share.total_amount,
                payment_method=share.payment_method,
                transaction_id=share.transaction_id,
                payment_proof_url=(
                    await create_private_download_url(
                        share.payment_proof,
                        expires_in=300,
                    )
                    if share.payment_proof
                    else None
                ),
                status=share.status,
                referral_code=share.referral_code,
                submitted_at=share.submitted_at,
                cashier_reviewed_at=share.cashier_reviewed_at,
                cash_credited_at=share.cash_credited_at,
                branch_accountant_verified_at=share.branch_accountant_verified_at,
                district_accountant_verified_at=share.district_accountant_verified_at,
                district_credited_at=share.district_credited_at,
                approved_at=share.approved_at,
                rejected_at=share.rejected_at,
                rejection_reason=share.rejection_reason,
            )
        )
    return MemberSharesOut(
        approved_share_count=sum(
            share.number_of_shares for share in approved_shares
        ),
        approved_share_amount=sum(
            (share.total_amount for share in approved_shares),
            Decimal("0.00"),
        ),
        shares=results,
    )


async def member_investments_out(
    db: Session,
    application: MemberApplication,
) -> list[InvestmentEnrollmentOut]:
    return await investment_enrollment_service.list_member_enrollments(db, application)
