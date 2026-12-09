import logging
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.account_application import SavingsAccountApplication
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.savings_account import SavingsAccount
from app.models.savings_scheme import SavingsScheme
from app.models.share import Share
from app.models.user import User
from app.schemas.super_admin_directory import (
    PaginatedResponse,
    SuperAdminApprovedMemberDetailOut,
    SuperAdminApprovedMemberReferralOut,
    SuperAdminApprovedMemberSummaryOut,
    SuperAdminApprovedSavingsOut,
    SuperAdminApprovedShareOut,
)
from app.schemas.member_registration import RegisteredByOut
from app.services import member_registration_service

logger = logging.getLogger(__name__)


def _branch_id(db: Session, branch_code: str | None) -> int | None:
    if branch_code is None:
        return None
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
        )
        .first()
    )
    if branch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Branch not found")
    return branch.id


def _search_pattern(search: str | None) -> str | None:
    if search is None:
        return None
    normalized_search = search.strip()
    if not normalized_search:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "search cannot be blank",
        )
    escaped_search = (
        normalized_search.replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )
    return f"%{escaped_search}%"


def list_approved_member_summaries(
    db: Session,
    branch_code: str | None,
    search: str | None,
    limit: int,
    offset: int,
) -> PaginatedResponse[SuperAdminApprovedMemberSummaryOut]:
    branch_id = _branch_id(db, branch_code)
    pattern = _search_pattern(search)
    query = (
        db.query(MemberApplication, Office, User)
        .join(Office, Office.id == MemberApplication.branch_office_id)
        .outerjoin(User, User.id == MemberApplication.referred_by_user_id)
        .filter(
            MemberApplication.application_status == "approved",
            Office.office_type == "branch",
        )
    )
    if branch_id is not None:
        query = query.filter(Office.id == branch_id)
    if pattern is not None:
        query = query.filter(
            or_(
                MemberApplication.application_code.ilike(pattern, escape="\\"),
                MemberApplication.member_code.ilike(pattern, escape="\\"),
                MemberApplication.full_name.ilike(pattern, escape="\\"),
                MemberApplication.phone.ilike(pattern, escape="\\"),
                MemberApplication.referral_code.ilike(pattern, escape="\\"),
                MemberApplication.registered_by_referral_code.ilike(
                    pattern,
                    escape="\\",
                ),
            )
        )

    total = query.count()
    rows = (
        query.order_by(
            MemberApplication.approved_at.desc(),
            MemberApplication.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    return PaginatedResponse(
        items=[
            SuperAdminApprovedMemberSummaryOut(
                application_code=application.application_code,
                member_code=application.member_code,
                full_name=application.full_name,
                phone=application.phone,
                branch_code=branch.code,
                branch_name=branch.name,
                registered_by=(
                    RegisteredByOut(
                        referral_code=application.registered_by_referral_code,
                        staff_code=application.registered_by_staff_code or "",
                        name=application.registered_by_name,
                        role=application.registered_by_role or "",
                    )
                    if application.registered_by_name
                    else None
                ),
                referral_code=application.referral_code,
                referral_person_name=referrer.full_name if referrer else None,
                payment_method=application.payment_method,
                payment_status=application.payment_status,
                application_status=application.application_status,
                approved_at=application.approved_at,
                created_at=application.created_at,
            )
            for application, branch, referrer in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


def update_approved_member_referral(
    db: Session,
    member_code: str,
    referral_code: str | None,
) -> SuperAdminApprovedMemberReferralOut:
    normalized_member_code = member_code.strip().upper()
    if not normalized_member_code:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "member_code cannot be blank",
        )
    application = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.member_code == normalized_member_code,
            MemberApplication.application_status == "approved",
        )
        .with_for_update()
        .first()
    )
    if application is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approved member not found")

    referrer = None
    if referral_code is not None:
        normalized_referral_code = referral_code.strip().upper()
        if not normalized_referral_code:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "referral_code cannot be blank; send null to clear it",
            )
        referrer = (
            db.query(User)
            .filter(
                User.referral_code == normalized_referral_code,
                User.is_active.is_(True),
            )
            .first()
        )
        if referrer is None or not is_office_active(db, referrer.office_id):
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                "Active staff referral code not found",
            )

    application.referral_code = referrer.referral_code if referrer else None
    application.referred_by_user_id = referrer.id if referrer else None
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not update approved member referral attribution")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not update approved member referral attribution",
        ) from exc

    return SuperAdminApprovedMemberReferralOut(
        member_code=application.member_code or normalized_member_code,
        member_name=application.full_name,
        referral_code=application.referral_code,
        referral_person_name=referrer.full_name if referrer else None,
    )


async def get_approved_member_detail(
    db: Session,
    super_admin: User,
    member_code: str,
) -> SuperAdminApprovedMemberDetailOut:
    normalized_code = member_code.strip().upper()
    members = await member_registration_service.list_approved_member_applications(
        db,
        super_admin,
        member_code=normalized_code,
    )
    if not members:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approved member not found")

    application = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.member_code == normalized_code,
            MemberApplication.application_status == "approved",
        )
        .first()
    )
    if application is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Approved member not found")
    aadhaar_number, pan_last4 = member_registration_service._pending_member_numbers(
        application
    )
    branch_code = members[0].branch_code
    branch_name = members[0].branch_name
    shares = (
        db.query(Share)
        .filter(
            Share.member_application_id == application.id,
            Share.status == "APPROVED",
        )
        .order_by(Share.approved_at.desc(), Share.id.desc())
        .all()
    )
    savings_rows = (
        db.query(SavingsAccountApplication, SavingsScheme, SavingsAccount)
        .join(
            SavingsScheme,
            SavingsScheme.id == SavingsAccountApplication.scheme_id,
        )
        .outerjoin(
            SavingsAccount,
            SavingsAccount.application_id == SavingsAccountApplication.id,
        )
        .filter(
            SavingsAccountApplication.member_application_id == application.id,
            SavingsAccountApplication.application_status == "approved",
        )
        .order_by(
            SavingsAccountApplication.created_at.desc(),
            SavingsAccountApplication.id.desc(),
        )
        .all()
    )
    return SuperAdminApprovedMemberDetailOut(
        **members[0].model_dump(),
        aadhaar_number=aadhaar_number,
        pan_last4=pan_last4,
        total_shares=sum(share.number_of_shares for share in shares),
        total_share_amount=sum(
            (share.total_amount for share in shares),
            Decimal("0.00"),
        ),
        shares=[
            SuperAdminApprovedShareOut(
                share_number=share.share_number,
                source_type=share.source_type,
                member_code=share.member_code or application.member_code,
                member_name=application.full_name,
                branch_code=branch_code,
                branch_name=branch_name,
                number_of_shares=share.number_of_shares,
                share_amount=share.share_amount,
                total_amount=share.total_amount,
                payment_method=share.payment_method,
                transaction_id=share.transaction_id,
                approved_at=share.approved_at,
                submitted_at=share.submitted_at,
            )
            for share in shares
        ],
        total_savings_balance=sum(
            (account.balance for _, _, account in savings_rows if account),
            Decimal("0.00"),
        ),
        savings_accounts=[
            SuperAdminApprovedSavingsOut(
                application_code=savings_application.application_code,
                member_code=application.member_code,
                member_name=application.full_name,
                branch_code=branch_code,
                branch_name=branch_name,
                scheme_code=scheme.code,
                scheme_name=scheme.name,
                deposit_amount=savings_application.deposit_amount,
                payment_method=savings_application.payment_method,
                payment_transaction_id=savings_application.payment_transaction_id,
                application_status=savings_application.application_status,
                account_number=account.account_number if account else None,
                account_balance=account.balance if account else None,
                opened_at=account.opened_at if account else None,
                created_at=savings_application.created_at,
            )
            for savings_application, scheme, account in savings_rows
        ],
    )


def list_approved_savings_accounts(
    db: Session,
    branch_code: str | None,
    search: str | None,
    limit: int,
    offset: int,
) -> PaginatedResponse[SuperAdminApprovedSavingsOut]:
    branch_id = _branch_id(db, branch_code)
    pattern = _search_pattern(search)
    query = (
        db.query(
            SavingsAccountApplication,
            MemberApplication,
            Office,
            SavingsScheme,
            SavingsAccount,
        )
        .join(
            MemberApplication,
            MemberApplication.id == SavingsAccountApplication.member_application_id,
        )
        .join(Office, Office.id == SavingsAccountApplication.branch_office_id)
        .join(SavingsScheme, SavingsScheme.id == SavingsAccountApplication.scheme_id)
        .outerjoin(
            SavingsAccount,
            SavingsAccount.application_id == SavingsAccountApplication.id,
        )
        .filter(
            SavingsAccountApplication.application_status == "approved",
            Office.office_type == "branch",
        )
    )
    if branch_id is not None:
        query = query.filter(Office.id == branch_id)
    if pattern is not None:
        query = query.filter(
            or_(
                SavingsAccountApplication.application_code.ilike(
                    pattern,
                    escape="\\",
                ),
                MemberApplication.member_code.ilike(pattern, escape="\\"),
                MemberApplication.full_name.ilike(pattern, escape="\\"),
                SavingsAccount.account_number.ilike(pattern, escape="\\"),
            )
        )

    total = query.count()
    rows = (
        query.order_by(
            SavingsAccountApplication.created_at.desc(),
            SavingsAccountApplication.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    return PaginatedResponse(
        items=[
            SuperAdminApprovedSavingsOut(
                application_code=application.application_code,
                member_code=member.member_code,
                member_name=member.full_name,
                branch_code=branch.code,
                branch_name=branch.name,
                scheme_code=scheme.code,
                scheme_name=scheme.name,
                deposit_amount=application.deposit_amount,
                payment_method=application.payment_method,
                payment_transaction_id=application.payment_transaction_id,
                application_status=application.application_status,
                account_number=account.account_number if account else None,
                account_balance=account.balance if account else None,
                opened_at=account.opened_at if account else None,
                created_at=application.created_at,
            )
            for application, member, branch, scheme, account in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


def list_approved_shares(
    db: Session,
    branch_code: str | None,
    search: str | None,
    limit: int,
    offset: int,
) -> PaginatedResponse[SuperAdminApprovedShareOut]:
    branch_id = _branch_id(db, branch_code)
    pattern = _search_pattern(search)
    query = (
        db.query(Share, MemberApplication, Office)
        .join(MemberApplication, MemberApplication.id == Share.member_application_id)
        .join(Office, Office.id == MemberApplication.branch_office_id)
        .filter(
            Share.status == "APPROVED",
            Office.office_type == "branch",
        )
    )
    if branch_id is not None:
        query = query.filter(Office.id == branch_id)
    if pattern is not None:
        query = query.filter(
            or_(
                Share.share_number.ilike(pattern, escape="\\"),
                MemberApplication.member_code.ilike(pattern, escape="\\"),
                MemberApplication.full_name.ilike(pattern, escape="\\"),
            )
        )

    total = query.count()
    rows = (
        query.order_by(Share.approved_at.desc(), Share.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return PaginatedResponse(
        items=[
            SuperAdminApprovedShareOut(
                share_number=share.share_number,
                source_type=share.source_type,
                member_code=share.member_code or member.member_code,
                member_name=member.full_name,
                branch_code=branch.code,
                branch_name=branch.name,
                number_of_shares=share.number_of_shares,
                share_amount=share.share_amount,
                total_amount=share.total_amount,
                payment_method=share.payment_method,
                transaction_id=share.transaction_id,
                approved_at=share.approved_at,
                submitted_at=share.submitted_at,
            )
            for share, member, branch in rows
        ],
        total=total,
        limit=limit,
        offset=offset,
    )
