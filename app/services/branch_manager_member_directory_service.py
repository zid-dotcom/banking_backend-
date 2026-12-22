from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.member_application import MemberApplication
from app.models.member_login import MemberLogin
from app.models.office import Office
from app.models.user import User
from app.schemas.branch_manager_member_directory import (
    ApprovedMemberListOut,
    ApprovedMemberProfileOut,
    ApprovedMemberSavingsOut,
    ApprovedMemberSummaryOut,
)
from app.schemas.investment_enrollment import InvestmentEnrollmentOut
from app.schemas.member_auth import MemberSharesOut
from app.schemas.member_auth import MemberFixedDepositAccountDetailsOut
from app.services import member_auth_service


def _branch_for_manager(db: Session, manager: User) -> Office:
    branch = db.get(Office, manager.office_id)
    if (
        not branch
        or branch.office_type != "branch"
        or not is_office_active(db, branch.id)
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to an active branch",
        )
    return branch


def list_approved_members(
    db: Session,
    manager: User,
    limit: int,
    offset: int,
    search: str | None,
) -> ApprovedMemberListOut:
    branch = _branch_for_manager(db, manager)
    return list_approved_members_for_branch(
        db,
        branch,
        limit,
        offset,
        search,
    )


def list_approved_members_for_branch(
    db: Session,
    branch: Office,
    limit: int,
    offset: int,
    search: str | None,
) -> ApprovedMemberListOut:
    query = db.query(MemberApplication).filter(
        MemberApplication.branch_office_id == branch.id,
        MemberApplication.application_status == "approved",
        MemberApplication.member_code.isnot(None),
    )
    if search is not None:
        normalized_search = search.strip()
        if not normalized_search:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "search cannot be blank",
            )
        pattern = (
            "%"
            + normalized_search.replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
            + "%"
        )
        query = query.filter(
            or_(
                MemberApplication.application_code.ilike(pattern, escape="\\"),
                MemberApplication.member_code.ilike(pattern, escape="\\"),
                MemberApplication.full_name.ilike(pattern, escape="\\"),
                MemberApplication.phone.ilike(pattern, escape="\\"),
            )
        )
    total = query.count()
    members = (
        query.order_by(
            MemberApplication.approved_at.desc(),
            MemberApplication.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    member_ids = [member.id for member in members]
    logins = (
        db.query(MemberLogin)
        .filter(MemberLogin.member_application_id.in_(member_ids))
        .all()
        if member_ids
        else []
    )
    password_set_by_member_id = {
        login.member_application_id: (
            login.password_hash is not None and login.activated_at is not None
        )
        for login in logins
    }
    return ApprovedMemberListOut(
        items=[
            ApprovedMemberSummaryOut(
                member_id=member.id,
                application_code=member.application_code,
                member_code=member.member_code,
                full_name=member.full_name,
                phone=member.phone,
                approved_at=member.approved_at,
                member_password_set=password_set_by_member_id.get(
                    member.id,
                    False,
                ),
            )
            for member in members
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


def _approved_member_for_manager(
    db: Session,
    manager: User,
    member_id: int,
) -> MemberApplication:
    branch = _branch_for_manager(db, manager)
    member = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.id == member_id,
            MemberApplication.branch_office_id == branch.id,
            MemberApplication.application_status == "approved",
            MemberApplication.member_code.isnot(None),
        )
        .first()
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approved member not found")
    return member


async def get_approved_member_profile(
    db: Session,
    manager: User,
    member_id: int,
) -> ApprovedMemberProfileOut:
    member = _approved_member_for_manager(db, manager, member_id)
    return await approved_member_profile_out(db, member)


async def approved_member_profile_out(
    db: Session,
    member: MemberApplication,
) -> ApprovedMemberProfileOut:
    profile = await member_auth_service.member_profile_out(db, member)
    login = (
        db.query(MemberLogin)
        .filter(MemberLogin.member_application_id == member.id)
        .first()
    )
    return ApprovedMemberProfileOut(
        **profile.model_dump(),
        member_id=member.id,
        member_password_set=(
            login is not None
            and login.password_hash is not None
            and login.activated_at is not None
        ),
    )


async def get_approved_member_savings(
    db: Session,
    manager: User,
    member_id: int,
) -> ApprovedMemberSavingsOut:
    member = _approved_member_for_manager(db, manager, member_id)
    return await approved_member_savings_out(db, member)


async def approved_member_savings_out(
    db: Session,
    member: MemberApplication,
) -> ApprovedMemberSavingsOut:
    savings_accounts = await member_auth_service.member_savings_accounts_out(
        db,
        member,
    )
    return ApprovedMemberSavingsOut(
        total_savings_balance=sum(
            (account.account_balance for account in savings_accounts),
            Decimal("0.00"),
        ),
        savings_accounts=savings_accounts,
    )


async def get_approved_member_shares(
    db: Session,
    manager: User,
    member_id: int,
) -> MemberSharesOut:
    member = _approved_member_for_manager(db, manager, member_id)
    return await approved_member_shares_out(db, member)


async def approved_member_shares_out(
    db: Session,
    member: MemberApplication,
) -> MemberSharesOut:
    return await member_auth_service.member_shares_out(db, member)


async def get_approved_member_investments(
    db: Session,
    manager: User,
    member_id: int,
) -> list[InvestmentEnrollmentOut]:
    member = _approved_member_for_manager(db, manager, member_id)
    return await approved_member_investments_out(db, member)


async def approved_member_investments_out(
    db: Session,
    member: MemberApplication,
) -> list[InvestmentEnrollmentOut]:
    return await member_auth_service.member_investments_out(db, member)


async def approved_member_fixed_deposit_accounts_out(
    db: Session,
    member: MemberApplication,
) -> list[MemberFixedDepositAccountDetailsOut]:
    return await member_auth_service.member_fixed_deposit_accounts_out(db, member)


async def get_approved_member_fixed_deposit_accounts(
    db: Session,
    manager: User,
    member_id: int,
) -> list[MemberFixedDepositAccountDetailsOut]:
    member = _approved_member_for_manager(db, manager, member_id)
    return await approved_member_fixed_deposit_accounts_out(db, member)

