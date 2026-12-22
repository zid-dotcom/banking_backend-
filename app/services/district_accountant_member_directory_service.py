from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.user import User
from app.schemas.branch_manager_member_directory import (
    ApprovedMemberListOut,
    ApprovedMemberProfileOut,
    ApprovedMemberSavingsOut,
)
from app.schemas.investment_enrollment import InvestmentEnrollmentOut
from app.schemas.member_auth import (
    MemberFixedDepositAccountDetailsOut,
    MemberSharesOut,
)
from app.services import branch_manager_member_directory_service as directory_service


def _district_for_accountant(db: Session, accountant: User) -> Office:
    district = db.get(Office, accountant.office_id)
    if (
        not district
        or district.office_type != "district"
        or not is_office_active(db, district.id)
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to an active district office",
        )
    return district


def _branch_in_district(
    db: Session,
    district: Office,
    branch_code: str,
) -> Office:
    normalized_code = branch_code.strip().upper()
    if not normalized_code:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "branch_code cannot be blank",
        )
    branch = (
        db.query(Office)
        .filter(
            Office.code == normalized_code,
            Office.office_type == "branch",
            Office.district_id == district.id,
        )
        .first()
    )
    if branch is None or not is_office_active(db, branch.id):
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Branch not found within your district",
        )
    return branch


def list_approved_members(
    db: Session,
    accountant: User,
    branch_code: str,
    limit: int,
    offset: int,
    search: str | None,
) -> ApprovedMemberListOut:
    district = _district_for_accountant(db, accountant)
    branch = _branch_in_district(db, district, branch_code)
    return directory_service.list_approved_members_for_branch(
        db,
        branch,
        limit,
        offset,
        search,
    )


def _approved_member_in_district(
    db: Session,
    accountant: User,
    member_id: int,
) -> MemberApplication:
    district = _district_for_accountant(db, accountant)
    member = (
        db.query(MemberApplication)
        .join(Office, Office.id == MemberApplication.branch_office_id)
        .filter(
            MemberApplication.id == member_id,
            MemberApplication.application_status == "approved",
            MemberApplication.member_code.isnot(None),
            Office.office_type == "branch",
            Office.district_id == district.id,
        )
        .first()
    )
    if member is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approved member not found")
    return member


async def get_approved_member_profile(
    db: Session,
    accountant: User,
    member_id: int,
) -> ApprovedMemberProfileOut:
    member = _approved_member_in_district(db, accountant, member_id)
    return await directory_service.approved_member_profile_out(db, member)


async def get_approved_member_savings(
    db: Session,
    accountant: User,
    member_id: int,
) -> ApprovedMemberSavingsOut:
    member = _approved_member_in_district(db, accountant, member_id)
    return await directory_service.approved_member_savings_out(db, member)


async def get_approved_member_shares(
    db: Session,
    accountant: User,
    member_id: int,
) -> MemberSharesOut:
    member = _approved_member_in_district(db, accountant, member_id)
    return await directory_service.approved_member_shares_out(db, member)


async def get_approved_member_investments(
    db: Session,
    accountant: User,
    member_id: int,
) -> list[InvestmentEnrollmentOut]:
    member = _approved_member_in_district(db, accountant, member_id)
    return await directory_service.approved_member_investments_out(db, member)


async def get_approved_member_fixed_deposit_accounts(
    db: Session,
    accountant: User,
    member_id: int,
) -> list[MemberFixedDepositAccountDetailsOut]:
    member = _approved_member_in_district(db, accountant, member_id)
    return await directory_service.approved_member_fixed_deposit_accounts_out(
        db,
        member,
    )
