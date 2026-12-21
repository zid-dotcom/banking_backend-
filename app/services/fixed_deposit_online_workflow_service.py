import logging
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.account_application import FixedDepositAccountApplication
from app.models.fixed_deposit_application_review import (
    FixedDepositApplicationReview,
)
from app.models.office import Office
from app.models.role import Role
from app.models.user import User
from app.schemas.fixed_deposit_cash_workflow import (
    FixedDepositCashApplicationOut,
    FixedDepositCashManagerDecision,
    FixedDepositOnlinePaymentDecision,
)
from app.services.cost_centre_service import lock_cost_centre_for_branch
from app.services.fixed_deposit_cash_workflow_service import (
    _application_out,
    _review_rows,
    _workflow_stage,
)
from app.services.fixed_deposit_manager_decision_service import decide_as_manager
from app.services.savings_cash_workflow_service import _branch_for_staff

logger = logging.getLogger(__name__)


def _pending_online_application(
    db: Session,
    application_code: str,
    *,
    branch_id: int | None = None,
    district_id: int | None = None,
) -> FixedDepositAccountApplication:
    query = (
        db.query(FixedDepositAccountApplication)
        .join(Office, Office.id == FixedDepositAccountApplication.branch_office_id)
        .filter(
            FixedDepositAccountApplication.application_code == application_code,
            FixedDepositAccountApplication.payment_method == "online",
            FixedDepositAccountApplication.application_status == "pending",
        )
    )
    if branch_id is not None:
        query = query.filter(
            FixedDepositAccountApplication.branch_office_id == branch_id
        )
    if district_id is not None:
        query = query.filter(
            Office.district_id == district_id,
            Office.office_type == "branch",
        )
    application = query.with_for_update().first()
    if application is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Pending online Fixed Deposit application not found in your office",
        )
    return application


async def _list_actionable(
    db: Session,
    applications: list[FixedDepositAccountApplication],
    stages: set[str],
) -> list[FixedDepositCashApplicationOut]:
    if not applications:
        return []
    review_rows = (
        db.query(FixedDepositApplicationReview)
        .filter(
            FixedDepositApplicationReview.application_id.in_(
                [application.id for application in applications]
            )
        )
        .order_by(FixedDepositApplicationReview.id)
        .all()
    )
    reviews_by_application: dict[int, list[FixedDepositApplicationReview]] = {}
    for review in review_rows:
        reviews_by_application.setdefault(review.application_id, []).append(review)

    results = []
    for application in applications:
        reviews = reviews_by_application.get(application.id, [])
        if _workflow_stage(application, reviews) in stages:
            results.append(await _application_out(db, application, reviews))
    return results


async def list_accountant_pending_online(
    db: Session,
    accountant: User,
) -> list[FixedDepositCashApplicationOut]:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    applications = (
        db.query(FixedDepositAccountApplication)
        .filter(
            FixedDepositAccountApplication.branch_office_id == branch.id,
            FixedDepositAccountApplication.payment_method == "online",
            FixedDepositAccountApplication.application_status == "pending",
        )
        .order_by(
            FixedDepositAccountApplication.created_at,
            FixedDepositAccountApplication.id,
        )
        .all()
    )
    return await _list_actionable(
        db,
        applications,
        {
            "online_accountant_pending",
            "online_accountant_forward_manager",
            "online_accountant_after_district",
        },
    )


async def _save_online_review(
    db: Session,
    application: FixedDepositAccountApplication,
    reviewer: User,
    stage: str,
    decision: str,
    note: str | None,
) -> FixedDepositCashApplicationOut:
    db.add(
        FixedDepositApplicationReview(
            application_id=application.id,
            stage=stage,
            decision=decision,
            reviewed_by_user_id=reviewer.id,
            reviewed_at=datetime.utcnow(),
            note=note.strip() if note and note.strip() else None,
        )
    )
    try:
        db.commit()
        db.refresh(application)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Fixed Deposit online workflow changed concurrently; reload and retry",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save Fixed Deposit online workflow review")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save Fixed Deposit online workflow review",
        ) from exc
    return await _application_out(db, application, _review_rows(db, application.id))


async def review_online_as_accountant(
    db: Session,
    application_code: str,
    decision: FixedDepositOnlinePaymentDecision,
    accountant: User,
) -> FixedDepositCashApplicationOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    application = _pending_online_application(
        db,
        application_code,
        branch_id=branch.id,
    )
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) not in {
        "online_accountant_pending",
        "online_accountant_after_district",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online Fixed Deposit payment is not awaiting Branch Accountant verification",
        )
    if application.submitted_by == accountant.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The staff member who submitted the application cannot verify its payment",
        )
    if decision.status == "credited":
        try:
            lock_cost_centre_for_branch(db, branch.id)
        except HTTPException:
            db.rollback()
            raise
    return await _save_online_review(
        db,
        application,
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
    accountants = (
        db.query(User)
        .join(Role, Role.id == User.role_id)
        .filter(
            User.office_id == district_id,
            User.is_active.is_(True),
            Role.code == "DISTRICT_ACCOUNTANT",
        )
        .all()
    )
    return any(is_office_active(db, user.office_id) for user in accountants)


async def forward_online_to_district(
    db: Session,
    application_code: str,
    accountant: User,
) -> FixedDepositCashApplicationOut:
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
    application = _pending_online_application(
        db,
        application_code,
        branch_id=branch.id,
    )
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) not in {
        "online_accountant_pending",
        "online_accountant_after_district",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online Fixed Deposit application cannot be forwarded for District verification",
        )
    return await _save_online_review(
        db,
        application,
        accountant,
        "district_forward",
        "forwarded_to_district",
        None,
    )


async def list_district_pending_online(
    db: Session,
    accountant: User,
) -> list[FixedDepositCashApplicationOut]:
    district = _district_for_accountant(db, accountant)
    applications = (
        db.query(FixedDepositAccountApplication)
        .join(Office, Office.id == FixedDepositAccountApplication.branch_office_id)
        .filter(
            Office.district_id == district.id,
            Office.office_type == "branch",
            FixedDepositAccountApplication.payment_method == "online",
            FixedDepositAccountApplication.application_status == "pending",
        )
        .order_by(
            FixedDepositAccountApplication.created_at,
            FixedDepositAccountApplication.id,
        )
        .all()
    )
    return await _list_actionable(db, applications, {"district_accountant_pending"})


async def review_online_as_district_accountant(
    db: Session,
    application_code: str,
    decision: FixedDepositOnlinePaymentDecision,
    accountant: User,
) -> FixedDepositCashApplicationOut:
    district = _district_for_accountant(db, accountant)
    application = _pending_online_application(
        db,
        application_code,
        district_id=district.id,
    )
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) != "district_accountant_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online Fixed Deposit payment is not awaiting District Accountant verification",
        )
    if application.submitted_by == accountant.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The staff member who submitted the application cannot verify its payment",
        )
    if decision.status == "credited":
        try:
            lock_cost_centre_for_branch(db, application.branch_office_id)
        except HTTPException:
            db.rollback()
            raise
    return await _save_online_review(
        db,
        application,
        accountant,
        "district_accountant",
        decision.status,
        decision.note,
    )


async def forward_online_to_manager(
    db: Session,
    application_code: str,
    accountant: User,
) -> FixedDepositCashApplicationOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    application = _pending_online_application(
        db,
        application_code,
        branch_id=branch.id,
    )
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) not in {
        "online_accountant_forward_manager",
        "online_accountant_after_district",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only credited online Fixed Deposit applications can be forwarded to the Branch Manager",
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
        application,
        accountant,
        "branch_manager_forward",
        "forwarded_to_manager",
        None,
    )


async def list_manager_pending_online(
    db: Session,
    manager: User,
) -> list[FixedDepositCashApplicationOut]:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    applications = (
        db.query(FixedDepositAccountApplication)
        .filter(
            FixedDepositAccountApplication.branch_office_id == branch.id,
            FixedDepositAccountApplication.payment_method == "online",
            FixedDepositAccountApplication.application_status == "pending",
        )
        .order_by(
            FixedDepositAccountApplication.created_at,
            FixedDepositAccountApplication.id,
        )
        .all()
    )
    return await _list_actionable(db, applications, {"manager_pending"})


async def decide_online_as_manager(
    db: Session,
    application_code: str,
    decision: FixedDepositCashManagerDecision,
    manager: User,
) -> FixedDepositCashApplicationOut:
    return await decide_as_manager(
        db,
        application_code,
        decision,
        manager,
        payment_method="online",
    )
