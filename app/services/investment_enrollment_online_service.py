import logging
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.investment_enrollment import InvestmentEnrollment, InvestmentEnrollmentReview
from app.models.office import Office
from app.models.role import Role
from app.models.user import User
from app.schemas.investment_enrollment import (
    InvestmentEnrollmentManagerDecision,
    InvestmentEnrollmentOnlinePaymentDecision,
    InvestmentEnrollmentOut,
)
from app.services.cost_centre_service import lock_cost_centre_for_branch
from app.services.investment_enrollment_cash_service import decide_as_manager
from app.services.investment_enrollment_shared_service import (
    _branch_for_staff,
    _online_enrollment_out,
    _review_rows,
    _workflow_stage,
)

logger = logging.getLogger(__name__)


def _pending_online_enrollment(
    db: Session,
    application_code: str,
    *,
    branch_id: int | None = None,
    district_id: int | None = None,
) -> InvestmentEnrollment:
    query = (
        db.query(InvestmentEnrollment)
        .join(Office, Office.id == InvestmentEnrollment.branch_office_id)
        .filter(
            InvestmentEnrollment.application_code == application_code,
            InvestmentEnrollment.payment_method == "online",
            InvestmentEnrollment.application_status == "pending",
        )
    )
    if branch_id is not None:
        query = query.filter(InvestmentEnrollment.branch_office_id == branch_id)
    if district_id is not None:
        query = query.filter(
            Office.district_id == district_id,
            Office.office_type == "branch",
        )
    enrollment = query.with_for_update().first()
    if enrollment is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Pending online investment enrollment not found in your office",
        )
    return enrollment


async def _list_online_enrollments(
    db: Session,
    enrollments: list[InvestmentEnrollment],
    actionable_stages: set[str],
) -> list[InvestmentEnrollmentOut]:
    results = []
    for enrollment in enrollments:
        reviews = _review_rows(db, enrollment.id)
        if _workflow_stage(enrollment, reviews) in actionable_stages:
            results.append(await _online_enrollment_out(db, enrollment, reviews))
    return results


async def list_accountant_pending_online(
    db: Session,
    accountant: User,
) -> list[InvestmentEnrollmentOut]:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    enrollments = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.branch_office_id == branch.id,
            InvestmentEnrollment.payment_method == "online",
            InvestmentEnrollment.application_status == "pending",
        )
        .order_by(InvestmentEnrollment.created_at, InvestmentEnrollment.id)
        .all()
    )
    return await _list_online_enrollments(
        db,
        enrollments,
        {
            "online_accountant_pending",
            "online_accountant_forward_manager",
            "online_accountant_after_district",
        },
    )


async def _save_online_review(
    db: Session,
    enrollment: InvestmentEnrollment,
    reviewer: User,
    stage: str,
    decision: str,
    note: str | None,
) -> InvestmentEnrollmentOut:
    db.add(
        InvestmentEnrollmentReview(
            enrollment_id=enrollment.id,
            stage=stage,
            decision=decision,
            reviewed_by_user_id=reviewer.id,
            reviewed_at=datetime.utcnow(),
            note=note.strip() if note and note.strip() else None,
        )
    )
    try:
        db.commit()
        db.refresh(enrollment)
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save online investment enrollment review")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save online investment enrollment review",
        ) from exc
    return await _online_enrollment_out(
        db,
        enrollment,
        _review_rows(db, enrollment.id),
    )


async def review_online_as_accountant(
    db: Session,
    application_code: str,
    decision: InvestmentEnrollmentOnlinePaymentDecision,
    accountant: User,
) -> InvestmentEnrollmentOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    enrollment = _pending_online_enrollment(
        db,
        application_code,
        branch_id=branch.id,
    )
    reviews = _review_rows(db, enrollment.id)
    if _workflow_stage(enrollment, reviews) not in {
        "online_accountant_pending",
        "online_accountant_after_district",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online investment enrollment is not awaiting Branch Accountant verification",
        )
    if decision.status == "credited":
        try:
            lock_cost_centre_for_branch(db, branch.id)
        except HTTPException:
            db.rollback()
            raise
    return await _save_online_review(
        db,
        enrollment,
        accountant,
        "online_accountant",
        decision.status,
        decision.note,
    )


def _district_for_accountant(db: Session, accountant: User) -> Office:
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


async def forward_online_to_district(
    db: Session,
    application_code: str,
    accountant: User,
) -> InvestmentEnrollmentOut:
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
    enrollment = _pending_online_enrollment(
        db,
        application_code,
        branch_id=branch.id,
    )
    reviews = _review_rows(db, enrollment.id)
    if _workflow_stage(enrollment, reviews) not in {
        "online_accountant_pending",
        "online_accountant_forward_manager",
        "online_accountant_after_district",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online investment enrollment cannot be forwarded for District verification",
        )
    return await _save_online_review(
        db,
        enrollment,
        accountant,
        "district_forward",
        "forwarded_to_district",
        None,
    )


async def list_district_pending_online(
    db: Session,
    accountant: User,
) -> list[InvestmentEnrollmentOut]:
    district = _district_for_accountant(db, accountant)
    enrollments = (
        db.query(InvestmentEnrollment)
        .join(Office, Office.id == InvestmentEnrollment.branch_office_id)
        .filter(
            Office.district_id == district.id,
            Office.office_type == "branch",
            InvestmentEnrollment.payment_method == "online",
            InvestmentEnrollment.application_status == "pending",
        )
        .order_by(InvestmentEnrollment.created_at, InvestmentEnrollment.id)
        .all()
    )
    return await _list_online_enrollments(
        db,
        enrollments,
        {"district_accountant_pending"},
    )


async def review_online_as_district_accountant(
    db: Session,
    application_code: str,
    decision: InvestmentEnrollmentOnlinePaymentDecision,
    accountant: User,
) -> InvestmentEnrollmentOut:
    district = _district_for_accountant(db, accountant)
    enrollment = _pending_online_enrollment(
        db,
        application_code,
        district_id=district.id,
    )
    reviews = _review_rows(db, enrollment.id)
    if _workflow_stage(enrollment, reviews) != "district_accountant_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online investment enrollment is not awaiting District Accountant verification",
        )
    if enrollment.submitted_by == accountant.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The staff member who submitted the enrollment cannot verify its payment",
        )
    if decision.status == "credited":
        try:
            lock_cost_centre_for_branch(db, enrollment.branch_office_id)
        except HTTPException:
            db.rollback()
            raise
    return await _save_online_review(
        db,
        enrollment,
        accountant,
        "district_accountant",
        decision.status,
        decision.note,
    )


async def forward_online_to_manager(
    db: Session,
    application_code: str,
    accountant: User,
) -> InvestmentEnrollmentOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    enrollment = _pending_online_enrollment(
        db,
        application_code,
        branch_id=branch.id,
    )
    reviews = _review_rows(db, enrollment.id)
    stage = _workflow_stage(enrollment, reviews)
    if stage not in {
        "online_accountant_forward_manager",
        "online_accountant_after_district",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only credited online investment enrollments can be forwarded to the Branch Manager",
        )
    latest_credit = next(
        (
            review
            for review in reversed(reviews)
            if review.stage in {"online_accountant", "district_accountant"}
        ),
        None,
    )
    if latest_credit is None or latest_credit.decision != "credited":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Payment must be marked credited before forwarding to the Branch Manager",
        )
    return await _save_online_review(
        db,
        enrollment,
        accountant,
        "branch_manager_forward",
        "forwarded_to_manager",
        None,
    )


async def list_manager_pending_online(
    db: Session,
    manager: User,
) -> list[InvestmentEnrollmentOut]:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    enrollments = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.branch_office_id == branch.id,
            InvestmentEnrollment.payment_method == "online",
            InvestmentEnrollment.application_status == "pending",
        )
        .order_by(InvestmentEnrollment.created_at, InvestmentEnrollment.id)
        .all()
    )
    return await _list_online_enrollments(
        db,
        enrollments,
        {"manager_pending"},
    )


async def decide_online_as_manager(
    db: Session,
    application_code: str,
    decision: InvestmentEnrollmentManagerDecision,
    manager: User,
) -> InvestmentEnrollmentOut:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    enrollment = _pending_online_enrollment(
        db,
        application_code,
        branch_id=branch.id,
    )
    decide_as_manager(db, application_code, decision, manager)
    enrollment = (
        db.query(InvestmentEnrollment)
        .filter(InvestmentEnrollment.id == enrollment.id)
        .first()
    )
    if enrollment is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Investment enrollment disappeared after manager decision",
        )
    return await _online_enrollment_out(
        db,
        enrollment,
        _review_rows(db, enrollment.id),
    )
