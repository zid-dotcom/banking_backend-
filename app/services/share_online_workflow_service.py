import logging
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.role import Role
from app.models.share import Share
from app.models.share_workflow import ShareWorkflowReview
from app.models.user import User
from app.schemas.share import ShareManagerDecision, ShareWorkflowAuditOut
from app.schemas.share_online_workflow import (
    ShareOnlinePaymentDecision,
    ShareOnlineWorkflowOut,
)
from app.services.cost_centre_service import lock_cost_centre_for_branch
from app.services.object_storage_service import create_private_download_url
from app.services.share_workflow_service import (
    _actor_out,
    _append_review,
    _branch_for_staff,
    _reviews,
)

logger = logging.getLogger(__name__)


def _district_for_staff(db: Session, accountant: User) -> Office:
    role = db.get(Role, accountant.role_id)
    if not role or role.code != "DISTRICT_ACCOUNTANT":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Role is not allowed")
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


def _active_district_accountant_exists(db: Session, district_id: int) -> bool:
    return any(
        is_office_active(db, user.office_id)
        for user in (
            db.query(User)
            .join(Role, Role.id == User.role_id)
            .filter(
                User.office_id == district_id,
                User.is_active.is_(True),
                Role.code == "DISTRICT_ACCOUNTANT",
            )
            .all()
        )
    )


def _online_stage(share: Share, reviews: list[ShareWorkflowReview]) -> str:
    if share.status == "APPROVED":
        return "approved"
    if share.status == "REJECTED":
        return "rejected"
    if share.payment_method != "ONLINE":
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Online share workflow contains a non-online payment",
        )
    if not reviews or reviews[-1].stage == "submission":
        return "online_accountant_pending"

    latest = reviews[-1]
    if latest.stage == "online_accountant":
        return (
            "online_accountant_forward_manager"
            if latest.decision == "credited"
            else "online_accountant_pending"
        )
    if latest.stage == "district_forward":
        return "district_accountant_pending"
    if latest.stage == "district_accountant":
        return "online_accountant_after_district"
    if latest.stage == "branch_manager_forward":
        return "manager_pending"
    raise HTTPException(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "Pending online share has an invalid workflow history",
    )


async def _share_out(
    db: Session,
    share: Share,
    reviews: list[ShareWorkflowReview] | None = None,
) -> ShareOnlineWorkflowOut:
    member = db.get(MemberApplication, share.member_application_id)
    if not member:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Share references a missing member application",
        )
    review_rows = reviews if reviews is not None else _reviews(db, share.id)
    return ShareOnlineWorkflowOut(
        id=share.id,
        member_application_id=share.member_application_id,
        member_code=share.member_code,
        member_name=member.full_name,
        share_number=share.share_number,
        source_type=share.source_type,
        number_of_shares=share.number_of_shares,
        share_amount=share.share_amount,
        total_amount=share.total_amount,
        payment_method=share.payment_method,
        transaction_id=share.transaction_id,
        status=share.status,
        workflow_stage=_online_stage(share, review_rows),
        workflow_audit=[
            ShareWorkflowAuditOut(
                stage=review.stage,
                decision=review.decision,
                reviewed_by=_actor_out(db, review.reviewed_by_user_id),
                reviewed_at=review.reviewed_at,
                note=review.note,
            )
            for review in review_rows
        ],
        created_at=share.created_at,
        payment_proof_url=(
            await create_private_download_url(share.payment_proof, expires_in=300)
            if share.payment_proof
            else None
        ),
    )


def _locked_online_purchase(
    db: Session,
    share_id: int,
    *,
    branch_id: int | None = None,
    district_id: int | None = None,
) -> Share:
    query = (
        db.query(Share)
        .join(MemberApplication, MemberApplication.id == Share.member_application_id)
        .join(Office, Office.id == MemberApplication.branch_office_id)
        .filter(
            Share.id == share_id,
            Share.source_type == "purchase",
            Share.payment_method == "ONLINE",
            Share.status == "PENDING",
        )
    )
    if branch_id is not None:
        query = query.filter(MemberApplication.branch_office_id == branch_id)
    if district_id is not None:
        query = query.filter(
            Office.district_id == district_id,
            Office.office_type == "branch",
        )
    share = query.with_for_update().first()
    if not share:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Pending online share purchase not found in your office",
        )
    return share


def _online_purchases(db: Session, *, branch_id=None, district_id=None) -> list[Share]:
    query = (
        db.query(Share)
        .join(MemberApplication, MemberApplication.id == Share.member_application_id)
        .join(Office, Office.id == MemberApplication.branch_office_id)
        .filter(
            Share.source_type == "purchase",
            Share.payment_method == "ONLINE",
            Share.status == "PENDING",
        )
    )
    if branch_id is not None:
        query = query.filter(MemberApplication.branch_office_id == branch_id)
    if district_id is not None:
        query = query.filter(
            Office.district_id == district_id,
            Office.office_type == "branch",
        )
    return query.order_by(Share.submitted_at, Share.id).all()


async def _list_by_stage(
    db: Session,
    shares: list[Share],
    stages: set[str],
) -> list[ShareOnlineWorkflowOut]:
    results = []
    for share in shares:
        reviews = _reviews(db, share.id)
        if _online_stage(share, reviews) in stages:
            results.append(await _share_out(db, share, reviews))
    return results


async def list_accountant_pending_online_shares(
    db: Session,
    accountant: User,
) -> list[ShareOnlineWorkflowOut]:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    return await _list_by_stage(
        db,
        _online_purchases(db, branch_id=branch.id),
        {
            "online_accountant_pending",
            "online_accountant_after_district",
        },
    )


async def list_accountant_pending_manager_forward_online_shares(
    db: Session,
    accountant: User,
) -> list[ShareOnlineWorkflowOut]:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    return await _list_by_stage(
        db,
        _online_purchases(db, branch_id=branch.id),
        {"online_accountant_forward_manager"},
    )


async def review_online_share_as_accountant(
    db: Session,
    share_id: int,
    decision: ShareOnlinePaymentDecision,
    accountant: User,
) -> ShareOnlineWorkflowOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    share = _locked_online_purchase(db, share_id, branch_id=branch.id)
    reviews = _reviews(db, share.id)
    if _online_stage(share, reviews) not in {
        "online_accountant_pending",
        "online_accountant_after_district",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online share purchase is not awaiting Branch Accountant verification",
        )
    if decision.status == "credited":
        try:
            lock_cost_centre_for_branch(db, branch.id)
        except HTTPException:
            db.rollback()
            raise
    now = datetime.utcnow()
    share.branch_accountant_id = accountant.id
    share.branch_accountant_verified_at = now
    share.branch_verified_by = accountant.id if decision.status == "credited" else None
    share.branch_verified_at = now if decision.status == "credited" else None
    _append_review(
        db,
        share,
        "online_accountant",
        decision.status,
        accountant,
        decision.note,
    )
    return await _commit(db, share, "Could not save Branch Accountant share verification")


async def forward_online_share_to_district(
    db: Session,
    share_id: int,
    accountant: User,
) -> ShareOnlineWorkflowOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    if not branch.district_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Your branch has no district office assigned",
        )
    if not _active_district_accountant_exists(db, branch.district_id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "No active District Accountant is assigned to this district",
        )
    share = _locked_online_purchase(db, share_id, branch_id=branch.id)
    reviews = _reviews(db, share.id)
    if _online_stage(share, reviews) not in {
        "online_accountant_pending",
        "online_accountant_after_district",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online share purchase cannot be forwarded for District verification",
        )
    _append_review(
        db,
        share,
        "district_forward",
        "forwarded_to_district",
        accountant,
    )
    return await _commit(db, share, "Could not forward share purchase to District Accountant")


async def list_district_pending_online_shares(
    db: Session,
    accountant: User,
) -> list[ShareOnlineWorkflowOut]:
    district = _district_for_staff(db, accountant)
    return await _list_by_stage(
        db,
        _online_purchases(db, district_id=district.id),
        {"district_accountant_pending"},
    )


async def review_online_share_as_district_accountant(
    db: Session,
    share_id: int,
    decision: ShareOnlinePaymentDecision,
    accountant: User,
) -> ShareOnlineWorkflowOut:
    district = _district_for_staff(db, accountant)
    share = _locked_online_purchase(db, share_id, district_id=district.id)
    reviews = _reviews(db, share.id)
    if _online_stage(share, reviews) != "district_accountant_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online share purchase is not awaiting District Accountant verification",
        )
    if share.submitted_by == accountant.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The staff member who submitted the share purchase cannot verify its payment",
        )
    if decision.status == "credited":
        member = db.get(MemberApplication, share.member_application_id)
        if not member:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Share references a missing member application",
            )
        try:
            lock_cost_centre_for_branch(db, member.branch_office_id)
        except HTTPException:
            db.rollback()
            raise
    now = datetime.utcnow()
    share.district_accountant_id = accountant.id
    share.district_accountant_verified_at = now
    share.district_credited_at = now if decision.status == "credited" else None
    _append_review(
        db,
        share,
        "district_accountant",
        decision.status,
        accountant,
        decision.note,
    )
    return await _commit(db, share, "Could not save District Accountant share verification")


async def forward_online_share_to_manager(
    db: Session,
    share_id: int,
    accountant: User,
) -> ShareOnlineWorkflowOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    share = _locked_online_purchase(db, share_id, branch_id=branch.id)
    reviews = _reviews(db, share.id)
    stage = _online_stage(share, reviews)
    if stage not in {
        "online_accountant_forward_manager",
        "online_accountant_after_district",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only credited online share purchases can be forwarded to the Branch Manager",
        )
    credit_review = next(
        (
            review
            for review in reversed(reviews)
            if review.stage in {"online_accountant", "district_accountant"}
            and review.decision == "credited"
        ),
        None,
    )
    if not credit_review or (
        stage == "online_accountant_after_district"
        and reviews[-1].decision != "credited"
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Payment must be marked credited before forwarding to the Branch Manager",
        )
    now = datetime.utcnow()
    share.branch_accountant_forwarded_by = accountant.id
    share.branch_accountant_forwarded_at = now
    share.branch_verified_by = accountant.id
    share.branch_verified_at = now
    _append_review(
        db,
        share,
        "branch_manager_forward",
        "forwarded_to_manager",
        accountant,
    )
    return await _commit(db, share, "Could not forward share purchase to Branch Manager")


async def list_manager_pending_online_shares(
    db: Session,
    manager: User,
) -> list[ShareOnlineWorkflowOut]:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    return await _list_by_stage(
        db,
        _online_purchases(db, branch_id=branch.id),
        {"manager_pending"},
    )


async def decide_online_share_purchase(
    db: Session,
    share_id: int,
    decision: ShareManagerDecision,
    manager: User,
) -> ShareOnlineWorkflowOut:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    share = _locked_online_purchase(db, share_id, branch_id=branch.id)
    reviews = _reviews(db, share.id)
    if _online_stage(share, reviews) != "manager_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online share purchase is not awaiting Branch Manager approval",
        )
    now = datetime.utcnow()
    if decision.status == "approved":
        share.status = "APPROVED"
        share.approved_by = manager.id
        share.approved_at = now
        share.rejection_reason = None
    else:
        share.status = "REJECTED"
        share.rejected_by = manager.id
        share.rejected_at = now
        share.rejection_reason = decision.note.strip()
    _append_review(
        db,
        share,
        "branch_manager",
        decision.status,
        manager,
        decision.note,
    )
    return await _commit(db, share, "Could not save Branch Manager share decision")


async def _commit(
    db: Session,
    share: Share,
    error_message: str,
) -> ShareOnlineWorkflowOut:
    try:
        db.commit()
        db.refresh(share)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception(error_message)
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_message,
        ) from exc
    return await _share_out(db, share)
