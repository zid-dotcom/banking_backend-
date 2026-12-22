from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_member, require_roles
from app.core.security import create_access_token
from app.models.member_application import MemberApplication
from app.models.user import User
from app.schemas.member_auth import (
    MemberActivationCodeOut,
    MemberActivationCodeRequest,
    MemberCurrentStatusOut,
    MemberFixedDepositAccountDetailsOut,
    MemberLoginRequest,
    MemberLoginResponse,
    MemberProfileOut,
    MemberPasswordReset,
    MemberPasswordResetCodeOut,
    MemberPasswordResetOut,
    MemberSavingsAccountDetailsOut,
    MemberSharesOut,
    MemberPasswordSetup,
    MemberPasswordSetupOut,
)
from app.schemas.investment_enrollment import InvestmentEnrollmentOut
from app.services import member_auth_service

router = APIRouter(prefix="/member-auth")


@router.post(
    "/activation-code",
    response_model=MemberActivationCodeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Member Authentication APIs"],
    summary="Issue a one-time activation code for an approved member",
    description=(
        "Allowed roles: BRANCH_MANAGER and SUPER_ADMIN. Branch Managers can issue "
        "codes only for approved members in their own branch. The code is shown once "
        "and expires after 24 hours."
    ),
)
def issue_member_activation_code(
    data: MemberActivationCodeRequest,
    db: Session = Depends(get_db),
    issuer: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return member_auth_service.issue_activation_code(db, data.member_code, issuer)


@router.post(
    "/password-reset-code",
    response_model=MemberPasswordResetCodeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Member Authentication APIs"],
    summary="Issue a one-time password reset code for an approved member",
    description=(
        "Branch Managers can issue a code only for an approved member in their "
        "branch. The code is shown once and expires after 24 hours."
    ),
)
def issue_member_password_reset_code(
    data: MemberActivationCodeRequest,
    db: Session = Depends(get_db),
    issuer: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return member_auth_service.issue_password_reset_code(
        db,
        data.member_code,
        issuer,
    )


@router.post(
    "/set-password",
    response_model=MemberPasswordSetupOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Member Authentication APIs"],
    summary="Set a member's first password using the activation code",
)
def set_member_password(
    data: MemberPasswordSetup,
    db: Session = Depends(get_db),
):
    return member_auth_service.set_member_password(db, data)


@router.post(
    "/reset-password",
    response_model=MemberPasswordResetOut,
    tags=["Member Authentication APIs"],
    summary="Reset a member password with a one-time reset code",
)
def reset_member_password(
    data: MemberPasswordReset,
    db: Session = Depends(get_db),
):
    return member_auth_service.reset_member_password(db, data)


@router.post(
    "/login",
    response_model=MemberLoginResponse,
    tags=["Member Authentication APIs"],
    summary="Member login using member code and password",
)
def member_login(
    data: MemberLoginRequest,
    db: Session = Depends(get_db),
):
    authenticated = member_auth_service.authenticate_member(
        db,
        data.member_code,
        data.password,
    )
    if authenticated is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid member code or password, or member account is not active",
        )
    login, application = authenticated
    return MemberLoginResponse(
        access_token=create_access_token(login.id, principal_type="member"),
        member=member_auth_service.member_status_out(application),
    )


@router.get(
    "/me",
    response_model=MemberProfileOut,
    response_model_exclude_none=True,
    tags=["Member Authentication APIs"],
    summary="Return the logged-in member's personal details and current status",
)
async def get_member_profile(
    db: Session = Depends(get_db),
    application: MemberApplication = Depends(get_current_member),
):
    return await member_auth_service.member_profile_out(db, application)


@router.get(
    "/me/savings-accounts",
    response_model=list[MemberSavingsAccountDetailsOut],
    response_model_exclude_none=True,
    tags=["Member Authentication APIs"],
    summary="List the logged-in member's Savings accounts and transactions",
)
async def get_member_savings_accounts(
    db: Session = Depends(get_db),
    application: MemberApplication = Depends(get_current_member),
):
    return await member_auth_service.member_savings_accounts_out(db, application)


@router.get(
    "/me/fixed-deposit-accounts",
    response_model=list[MemberFixedDepositAccountDetailsOut],
    response_model_exclude_none=True,
    tags=["Member Authentication APIs"],
    summary="List the logged-in member's approved Fixed Deposit accounts",
)
async def get_member_fixed_deposit_accounts(
    db: Session = Depends(get_db),
    application: MemberApplication = Depends(get_current_member),
):
    return await member_auth_service.member_fixed_deposit_accounts_out(
        db,
        application,
    )


@router.get(
    "/me/shares",
    response_model=MemberSharesOut,
    response_model_exclude_none=True,
    tags=["Member Authentication APIs"],
    summary="List the logged-in member's shares and purchase details",
)
async def get_member_shares(
    db: Session = Depends(get_db),
    application: MemberApplication = Depends(get_current_member),
):
    return await member_auth_service.member_shares_out(db, application)


@router.get(
    "/me/investments",
    response_model=list[InvestmentEnrollmentOut],
    response_model_exclude_none=True,
    tags=["Member Authentication APIs"],
    summary="List the logged-in member's investment enrollments and payments",
)
async def get_member_investments(
    db: Session = Depends(get_db),
    application: MemberApplication = Depends(get_current_member),
):
    return await member_auth_service.member_investments_out(db, application)
