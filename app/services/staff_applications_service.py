from datetime import date, datetime

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.account_application import SavingsAccountApplication
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.share import Share
from app.models.share_workflow import ShareWorkflowReview
from app.models.savings_account import SavingsCashApplicationReview
from app.models.user import User
from app.schemas.share import ShareWorkflowAuditOut, ShareWorkflowOut
from app.schemas.savings_cash_workflow import SavingsCashApplicationOut
from app.schemas.staff_applications import (
    ApprovedShareOut,
    ApprovedSharesListOut,
    StaffMemberApplicationOut,
)
from app.services import (
    member_registration_service,
    staff_workflow_history_service,
    savings_cash_workflow_service,
    share_workflow_service,
)
from app.services.share_online_workflow_service import (
    _online_stage as _online_share_stage,
)
from app.services.registration_share_service import registration_share_details


def _application_date_bounds(
    from_date: date | None,
    to_date: date | None,
    all_dates: bool,
) -> tuple[datetime | None, datetime | None]:
    if all_dates:
        if from_date is not None or to_date is not None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "all_dates cannot be combined with from_date or to_date",
            )
        return None, None
    return staff_workflow_history_service.history_date_bounds(
        from_date,
        to_date,
    )


def list_my_pending_member_applications(
    db: Session,
    staff: User,
    limit: int = 100,
    offset: int = 0,
    from_date: date | None = None,
    to_date: date | None = None,
    all_dates: bool = False,
) -> list[StaffMemberApplicationOut]:
    start_at, end_at = _application_date_bounds(
        from_date,
        to_date,
        all_dates,
    )
    query = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.submitted_by == staff.id,
            MemberApplication.application_status.in_(
                ("payment_pending", "approval_pending")
            ),
        )
    )
    if start_at is not None and end_at is not None:
        query = query.filter(
            MemberApplication.created_at >= start_at,
            MemberApplication.created_at < end_at,
        )
    applications = (
        query
        .order_by(MemberApplication.created_at.desc(), MemberApplication.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return _member_application_outputs(db, applications)


def list_my_approved_member_applications(
    db: Session,
    staff: User,
    limit: int = 100,
    offset: int = 0,
    from_date: date | None = None,
    to_date: date | None = None,
    all_dates: bool = False,
) -> list[StaffMemberApplicationOut]:
    start_at, end_at = _application_date_bounds(
        from_date,
        to_date,
        all_dates,
    )
    query = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.submitted_by == staff.id,
            MemberApplication.application_status == "approved",
        )
    )
    if start_at is not None and end_at is not None:
        query = query.filter(
            MemberApplication.created_at >= start_at,
            MemberApplication.created_at < end_at,
        )
    applications = (
        query
        .order_by(MemberApplication.created_at.desc(), MemberApplication.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return _member_application_outputs(db, applications)


def _member_application_outputs(
    db: Session,
    applications: list[MemberApplication],
) -> list[StaffMemberApplicationOut]:
    results = []
    for application in applications:
        branch = db.get(Office, application.branch_office_id)
        if not branch:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Member application references a missing branch",
            )
        audit = member_registration_service._workflow_audit_out(db, application)
        registration_shares, total_due = registration_share_details(db, application)
        submitted_by = audit.submitted_by
        if not submitted_by:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Member application has no submitting staff member",
            )
        results.append(
            StaffMemberApplicationOut(
                application_code=application.application_code,
                member_code=application.member_code,
                full_name=application.full_name,
                phone=application.phone,
                branch_code=branch.code,
                branch_name=branch.name,
                payment_method=application.payment_method,
                payment_status=application.payment_status,
                membership_fee=application.membership_fee,
                registration_shares=registration_shares,
                total_due=total_due,
                application_status=application.application_status,
                submitted_by=submitted_by,
                workflow_audit=audit,
                created_at=application.created_at,
                approved_at=application.approved_at,
            )
        )
    return results


def _share_application_outputs(
    db: Session,
    shares: list[Share],
) -> list[ShareWorkflowOut]:
    share_ids = [share.id for share in shares]
    reviews = (
        db.query(ShareWorkflowReview)
        .filter(ShareWorkflowReview.share_id.in_(share_ids))
        .order_by(ShareWorkflowReview.id)
        .all()
        if share_ids
        else []
    )
    reviews_by_share: dict[int, list[ShareWorkflowReview]] = {}
    for review in reviews:
        reviews_by_share.setdefault(review.share_id, []).append(review)

    results = []
    for share in shares:
        share_reviews = reviews_by_share.get(share.id, [])
        result = share_workflow_service._share_out(db, share, share_reviews)
        if share.payment_method == "ONLINE":
            result = result.model_copy(
                update={
                    "workflow_stage": _online_share_stage(share, share_reviews),
                }
            )
        results.append(result)
    return results


def _my_share_applications(
    db: Session,
    staff: User,
    share_status: str,
    limit: int,
    offset: int,
    from_date: date | None,
    to_date: date | None,
    all_dates: bool,
) -> list[ShareWorkflowOut]:
    start_at, end_at = _application_date_bounds(
        from_date,
        to_date,
        all_dates,
    )
    query = db.query(Share).filter(
        Share.submitted_by == staff.id,
        Share.source_type == "purchase",
        Share.status == share_status,
    )
    if start_at is not None and end_at is not None:
        query = query.filter(
            Share.created_at >= start_at,
            Share.created_at < end_at,
        )
    shares = (
        query
        .order_by(Share.created_at.desc(), Share.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return _share_application_outputs(db, shares)


def list_my_pending_share_applications(
    db: Session,
    staff: User,
    limit: int = 100,
    offset: int = 0,
    from_date: date | None = None,
    to_date: date | None = None,
    all_dates: bool = False,
) -> list[ShareWorkflowOut]:
    return _my_share_applications(
        db,
        staff,
        "PENDING",
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


def list_my_approved_share_applications(
    db: Session,
    staff: User,
    limit: int = 100,
    offset: int = 0,
    from_date: date | None = None,
    to_date: date | None = None,
    all_dates: bool = False,
) -> list[ShareWorkflowOut]:
    return _my_share_applications(
        db,
        staff,
        "APPROVED",
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


def _district_branch_id(
    db: Session,
    district: Office,
    branch_code: str | None,
) -> int | None:
    if branch_code is None:
        return None
    normalized_branch_code = branch_code.strip().upper()
    if not normalized_branch_code:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "branch_code cannot be blank",
        )
    branch = (
        db.query(Office)
        .filter(
            Office.code == normalized_branch_code,
            Office.office_type == "branch",
            Office.district_id == district.id,
        )
        .first()
    )
    if branch is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Branch not found within your district",
        )
    return branch.id


def list_district_approved_member_applications(
    db: Session,
    district_accountant: User,
    limit: int = 100,
    offset: int = 0,
    branch_code: str | None = None,
) -> list[StaffMemberApplicationOut]:
    district = savings_cash_workflow_service._district_for_staff(
        db,
        district_accountant,
    )
    branch_id = _district_branch_id(db, district, branch_code)
    query = (
        db.query(MemberApplication)
        .join(Office, Office.id == MemberApplication.branch_office_id)
        .filter(
            Office.district_id == district.id,
            Office.office_type == "branch",
            MemberApplication.application_status == "approved",
        )
    )
    if branch_id is not None:
        query = query.filter(MemberApplication.branch_office_id == branch_id)
    applications = (
        query
        .order_by(MemberApplication.approved_at.desc(), MemberApplication.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return _member_application_outputs(db, applications)


def _approved_shares_query(db: Session):
    return (
        db.query(Share, MemberApplication, Office)
        .join(MemberApplication, MemberApplication.id == Share.member_application_id)
        .join(Office, Office.id == MemberApplication.branch_office_id)
        .filter(
            Share.status == "APPROVED",
            Office.office_type == "branch",
        )
    )


def _approved_shares_result(
    db: Session,
    query,
    limit: int,
    offset: int,
) -> ApprovedSharesListOut:
    total, total_share_count, total_share_amount = query.with_entities(
        func.count(Share.id),
        func.coalesce(func.sum(Share.number_of_shares), 0),
        func.coalesce(func.sum(Share.total_amount), 0),
    ).one()
    rows = (
        query.order_by(Share.approved_at.desc(), Share.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return ApprovedSharesListOut(
        items=[
            _approved_share_out(db, share, member, branch)
            for share, member, branch in rows
        ],
        total=total,
        total_share_count=total_share_count,
        total_share_amount=total_share_amount,
        limit=limit,
        offset=offset,
    )


def _approved_share_out(
    db: Session,
    share: Share,
    member: MemberApplication,
    branch: Office,
) -> ApprovedShareOut:
    if share.source_type == "registration":
        workflow_audit = _registration_share_workflow_audit(db, share, member)
    else:
        reviews = share_workflow_service._reviews(db, share.id)
        workflow_audit = [
            ShareWorkflowAuditOut(
                stage=review.stage,
                decision=review.decision,
                reviewed_by=share_workflow_service._actor_out(
                    db,
                    review.reviewed_by_user_id,
                ),
                reviewed_at=review.reviewed_at,
                note=review.note,
            )
            for review in reviews
        ]
    return ApprovedShareOut(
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
        workflow_audit=workflow_audit,
    )


def _registration_share_workflow_audit(
    db: Session,
    share: Share,
    member: MemberApplication,
) -> list[ShareWorkflowAuditOut]:
    audit: list[ShareWorkflowAuditOut] = []

    def add_event(
        stage: str,
        decision: str,
        actor_id: int | None,
        reviewed_at: datetime | None,
        note: str | None = None,
    ) -> None:
        if actor_id is None or reviewed_at is None:
            return
        audit.append(
            ShareWorkflowAuditOut(
                stage=stage,
                decision=decision,
                reviewed_by=share_workflow_service._actor_out(db, actor_id),
                reviewed_at=reviewed_at,
                note=note,
            )
        )

    add_event(
        "submission",
        "submitted",
        share.submitted_by,
        share.submitted_at or member.created_at,
    )
    add_event(
        "cashier",
        "received" if share.cash_credited_at else "not_received",
        share.cashier_id,
        share.cashier_reviewed_at,
        member.cashier_review_note,
    )
    accountant_decision = (
        "approved" if member.payment_method == "cash" else "credited"
    )
    add_event(
        "accountant",
        accountant_decision,
        share.branch_accountant_id,
        share.branch_accountant_verified_at,
        member.payment_review_note,
    )
    add_event(
        "district_accountant",
        "credited" if share.district_credited_at else "not_credited",
        share.district_accountant_id,
        share.district_accountant_verified_at,
        member.district_verification_note,
    )
    add_event(
        "branch_manager_forward",
        "forwarded_to_manager",
        share.branch_accountant_forwarded_by,
        share.branch_accountant_forwarded_at,
    )
    add_event(
        "branch_manager",
        "approved" if share.status == "APPROVED" else "rejected",
        share.approved_by or share.rejected_by,
        share.approved_at or share.rejected_at,
        share.rejection_reason,
    )
    return sorted(audit, key=lambda event: event.reviewed_at)


def list_branch_approved_shares(
    db: Session,
    staff: User,
    role_code: str,
    limit: int = 100,
    offset: int = 0,
) -> ApprovedSharesListOut:
    branch = share_workflow_service._branch_for_staff(db, staff, role_code)
    query = _approved_shares_query(db).filter(
        MemberApplication.branch_office_id == branch.id
    )
    return _approved_shares_result(db, query, limit, offset)


def list_district_approved_shares(
    db: Session,
    district_accountant: User,
    limit: int = 100,
    offset: int = 0,
    branch_code: str | None = None,
) -> ApprovedSharesListOut:
    district = savings_cash_workflow_service._district_for_staff(
        db,
        district_accountant,
    )
    branch_id = _district_branch_id(db, district, branch_code)
    query = _approved_shares_query(db).filter(Office.district_id == district.id)
    if branch_id is not None:
        query = query.filter(MemberApplication.branch_office_id == branch_id)
    return _approved_shares_result(db, query, limit, offset)


async def _my_savings_applications(
    db: Session,
    staff: User,
    application_status: str,
    limit: int,
    offset: int,
    from_date: date | None,
    to_date: date | None,
    all_dates: bool,
) -> list[SavingsCashApplicationOut]:
    start_at, end_at = _application_date_bounds(
        from_date,
        to_date,
        all_dates,
    )
    query = (
        db.query(SavingsAccountApplication)
        .filter(
            SavingsAccountApplication.submitted_by == staff.id,
            SavingsAccountApplication.application_status == application_status,
        )
    )
    if start_at is not None and end_at is not None:
        query = query.filter(
            SavingsAccountApplication.created_at >= start_at,
            SavingsAccountApplication.created_at < end_at,
        )
    applications = (
        query
        .order_by(
            SavingsAccountApplication.created_at.desc(),
            SavingsAccountApplication.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    return await _savings_application_outputs(db, applications)


async def _savings_application_outputs(
    db: Session,
    applications: list[SavingsAccountApplication],
) -> list[SavingsCashApplicationOut]:
    application_ids = [application.id for application in applications]
    reviews = (
        db.query(SavingsCashApplicationReview)
        .filter(SavingsCashApplicationReview.application_id.in_(application_ids))
        .order_by(SavingsCashApplicationReview.id)
        .all()
        if application_ids
        else []
    )
    reviews_by_application: dict[int, list[SavingsCashApplicationReview]] = {}
    for review in reviews:
        reviews_by_application.setdefault(review.application_id, []).append(review)

    actor_cache = {}
    return [
        await savings_cash_workflow_service._application_out(
            db,
            application,
            reviews_by_application.get(application.id, []),
            actor_cache,
        )
        for application in applications
    ]


async def list_district_approved_savings_applications(
    db: Session,
    district_accountant: User,
    limit: int = 100,
    offset: int = 0,
    branch_code: str | None = None,
) -> list[SavingsCashApplicationOut]:
    district = savings_cash_workflow_service._district_for_staff(
        db,
        district_accountant,
    )
    branch_id = _district_branch_id(db, district, branch_code)
    query = (
        db.query(SavingsAccountApplication)
        .join(Office, Office.id == SavingsAccountApplication.branch_office_id)
        .filter(
            Office.district_id == district.id,
            Office.office_type == "branch",
            SavingsAccountApplication.application_status == "approved",
        )
    )
    if branch_id is not None:
        query = query.filter(SavingsAccountApplication.branch_office_id == branch_id)
    applications = (
        query
        .order_by(
            SavingsAccountApplication.created_at.desc(),
            SavingsAccountApplication.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    return await _savings_application_outputs(db, applications)


async def list_my_pending_savings_applications(
    db: Session,
    staff: User,
    limit: int = 100,
    offset: int = 0,
    from_date: date | None = None,
    to_date: date | None = None,
    all_dates: bool = False,
) -> list[SavingsCashApplicationOut]:
    return await _my_savings_applications(
        db,
        staff,
        "pending",
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


async def list_my_approved_savings_applications(
    db: Session,
    staff: User,
    limit: int = 100,
    offset: int = 0,
    from_date: date | None = None,
    to_date: date | None = None,
    all_dates: bool = False,
) -> list[SavingsCashApplicationOut]:
    return await _my_savings_applications(
        db,
        staff,
        "approved",
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )
