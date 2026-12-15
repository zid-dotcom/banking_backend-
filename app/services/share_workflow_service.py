from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.employee import Employee
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.role import Role
from app.models.share import Share
from app.models.share_workflow import ShareWorkflowReview
from app.models.user import User
from app.schemas.share import (
    ShareCashAccountantDecision,
    ShareCashReceiptDecision,
    ShareManagerDecision,
    ShareWorkflowActorOut,
    ShareWorkflowAuditOut,
    ShareWorkflowOut,
)
from app.services.cost_centre_service import lock_cost_centre_for_branch
from app.services.branch_cash_workflow_receipt_service import (
    record_cashier_workflow_payment,
)


def _branch_for_staff(db: Session, user: User, role_code: str) -> Office:
    role = db.get(Role, user.role_id)
    if not role or role.code != role_code:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Role is not allowed")
    branch = db.get(Office, user.office_id)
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


def _actor_out(db: Session, user_id: int) -> ShareWorkflowActorOut:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Share workflow audit references a missing user",
        )
    role = db.get(Role, user.role_id)
    if not role:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Share workflow audit references a user without a role",
        )
    employee = db.get(Employee, user.employee_id) if user.employee_id else None
    return ShareWorkflowActorOut(
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        staff_code=employee.employee_code if employee else user.username,
        role=role.name,
        role_code=role.code,
    )


def _reviews(db: Session, share_id: int) -> list[ShareWorkflowReview]:
    return (
        db.query(ShareWorkflowReview)
        .filter(ShareWorkflowReview.share_id == share_id)
        .order_by(ShareWorkflowReview.id)
        .all()
    )


def _workflow_stage(
    share: Share,
    reviews: list[ShareWorkflowReview],
) -> str:
    if share.status == "APPROVED":
        return "approved"
    if share.status == "REJECTED":
        return "rejected"
    if share.payment_method != "CASH":
        return "online_payment_pending"
    if not reviews or reviews[-1].stage == "submission":
        return "cashier_pending"

    last_review = reviews[-1]
    if last_review.stage == "cashier":
        return (
            "accountant_pending"
            if last_review.decision == "received"
            else "cashier_pending"
        )
    if last_review.stage == "accountant":
        return (
            "accountant_forward_manager"
            if last_review.decision == "credited"
            else "accountant_pending"
        )
    if last_review.stage == "branch_manager_forward":
        return "manager_pending"
    raise HTTPException(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "Pending share has an invalid workflow history",
    )


def _share_out(
    db: Session,
    share: Share,
    reviews: list[ShareWorkflowReview] | None = None,
) -> ShareWorkflowOut:
    member = db.get(MemberApplication, share.member_application_id)
    if not member:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Share references a missing member application",
        )
    review_rows = reviews if reviews is not None else _reviews(db, share.id)
    return ShareWorkflowOut(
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
        workflow_stage=_workflow_stage(share, review_rows),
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
    )


def _append_review(
    db: Session,
    share: Share,
    stage: str,
    decision: str,
    user: User,
    note: str | None = None,
) -> None:
    db.add(
        ShareWorkflowReview(
            share_id=share.id,
            stage=stage,
            decision=decision,
            reviewed_by_user_id=user.id,
            reviewed_at=datetime.utcnow(),
            note=note.strip() if note and note.strip() else None,
        )
    )


def _commit(db: Session, share: Share, error_message: str) -> ShareWorkflowOut:
    try:
        db.commit()
        db.refresh(share)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            error_message,
        ) from exc
    return _share_out(db, share)


def _locked_purchase(
    db: Session,
    share_id: int,
    branch_id: int,
) -> Share:
    share = (
        db.query(Share)
        .join(MemberApplication, MemberApplication.id == Share.member_application_id)
        .filter(
            Share.id == share_id,
            Share.source_type == "purchase",
            Share.payment_method == "CASH",
            Share.status == "PENDING",
            MemberApplication.branch_office_id == branch_id,
        )
        .with_for_update()
        .first()
    )
    if not share:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Pending cash share purchase not found in your branch",
        )
    return share


def _pending_cash_purchases(db: Session, branch_id: int) -> list[Share]:
    return (
        db.query(Share)
        .join(MemberApplication, MemberApplication.id == Share.member_application_id)
        .filter(
            Share.source_type == "purchase",
            Share.payment_method == "CASH",
            Share.status == "PENDING",
            MemberApplication.branch_office_id == branch_id,
        )
        .order_by(Share.submitted_at, Share.id)
        .all()
    )


def list_staff_pending_shares(db: Session, staff: User) -> list[ShareWorkflowOut]:
    shares = (
        db.query(Share)
        .filter(
            Share.submitted_by == staff.id,
            Share.source_type == "purchase",
            Share.status == "PENDING",
        )
        .order_by(Share.id.desc())
        .all()
    )
    return [_share_out(db, share) for share in shares]


def list_staff_approved_shares(db: Session, staff: User) -> list[ShareWorkflowOut]:
    shares = (
        db.query(Share)
        .filter(
            Share.submitted_by == staff.id,
            Share.source_type == "purchase",
            Share.status == "APPROVED",
        )
        .order_by(Share.id.desc())
        .all()
    )
    return [_share_out(db, share) for share in shares]


def list_cashier_pending_shares(db: Session, cashier: User) -> list[ShareWorkflowOut]:
    branch = _branch_for_staff(db, cashier, "CASHIER")
    return [
        _share_out(db, share)
        for share in _pending_cash_purchases(db, branch.id)
        if _workflow_stage(share, _reviews(db, share.id)) == "cashier_pending"
    ]


def review_share_cash_receipt(
    db: Session,
    share_id: int,
    decision: ShareCashReceiptDecision,
    cashier: User,
) -> ShareWorkflowOut:
    branch = _branch_for_staff(db, cashier, "CASHIER")
    share = _locked_purchase(db, share_id, branch.id)
    reviews = _reviews(db, share.id)
    if _workflow_stage(share, reviews) != "cashier_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Share purchase is not awaiting Cashier receipt verification",
        )
    now = datetime.utcnow()
    if decision.status == "received":
        lock_cost_centre_for_branch(db, branch.id)
        record_cashier_workflow_payment(
            db,
            cashier,
            branch.id,
            "share_purchase_payment",
            share.total_amount,
            share.share_number,
            decision.note,
            share_id=share.id,
        )
        share.cash_credited_at = now
    else:
        share.cash_credited_at = None
    share.cashier_id = cashier.id
    share.cashier_reviewed_at = now
    _append_review(
        db,
        share,
        "cashier",
        decision.status,
        cashier,
        decision.note,
    )
    return _commit(db, share, "Could not save Cashier share receipt verification")


def list_accountant_pending_cash_shares(
    db: Session,
    accountant: User,
) -> list[ShareWorkflowOut]:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    return [
        _share_out(db, share)
        for share in _pending_cash_purchases(db, branch.id)
        if _workflow_stage(share, _reviews(db, share.id))
        in {"accountant_pending", "accountant_forward_manager"}
    ]


def review_share_cash_as_accountant(
    db: Session,
    share_id: int,
    decision: ShareCashAccountantDecision,
    accountant: User,
) -> ShareWorkflowOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    share = _locked_purchase(db, share_id, branch.id)
    reviews = _reviews(db, share.id)
    if _workflow_stage(share, reviews) != "accountant_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Share purchase is not awaiting Branch Accountant verification",
        )
    cashier_review = next(
        (
            review
            for review in reversed(reviews)
            if review.stage == "cashier" and review.decision == "received"
        ),
        None,
    )
    if cashier_review and cashier_review.reviewed_by_user_id == accountant.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The staff member who received the cash cannot verify it",
        )
    now = datetime.utcnow()
    share.branch_accountant_id = accountant.id
    share.branch_accountant_verified_at = now
    share.branch_verified_by = accountant.id if decision.status == "credited" else None
    share.branch_verified_at = now if decision.status == "credited" else None
    _append_review(
        db,
        share,
        "accountant",
        decision.status,
        accountant,
        decision.note,
    )
    return _commit(db, share, "Could not save Branch Accountant share verification")


def forward_cash_share_to_manager(
    db: Session,
    share_id: int,
    accountant: User,
) -> ShareWorkflowOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    share = _locked_purchase(db, share_id, branch.id)
    reviews = _reviews(db, share.id)
    latest_accountant_review = next(
        (review for review in reversed(reviews) if review.stage == "accountant"),
        None,
    )
    if (
        _workflow_stage(share, reviews) != "accountant_forward_manager"
        or latest_accountant_review is None
        or latest_accountant_review.decision != "credited"
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only credited cash share purchases can be forwarded to the Branch Manager",
        )
    now = datetime.utcnow()
    share.branch_accountant_forwarded_by = accountant.id
    share.branch_accountant_forwarded_at = now
    _append_review(
        db,
        share,
        "branch_manager_forward",
        "forwarded_to_manager",
        accountant,
    )
    return _commit(db, share, "Could not forward share purchase to Branch Manager")


def list_manager_pending_shares(db: Session, manager: User) -> list[ShareWorkflowOut]:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    return [
        _share_out(db, share)
        for share in _pending_cash_purchases(db, branch.id)
        if _workflow_stage(share, _reviews(db, share.id)) == "manager_pending"
    ]


def decide_share_purchase(
    db: Session,
    share_id: int,
    decision: ShareManagerDecision,
    manager: User,
) -> ShareWorkflowOut:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    share = _locked_purchase(db, share_id, branch.id)
    reviews = _reviews(db, share.id)
    if _workflow_stage(share, reviews) != "manager_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Share purchase is not awaiting Branch Manager approval",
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
    return _commit(db, share, "Could not save Branch Manager share decision")
