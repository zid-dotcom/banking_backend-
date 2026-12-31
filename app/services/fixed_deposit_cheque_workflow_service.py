import logging
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.account_application import FixedDepositAccountApplication
from app.models.fixed_deposit_application_review import (
    FixedDepositApplicationReview,
)
from app.models.office import Office
from app.models.user import User
from app.schemas.fixed_deposit_cash_workflow import (
    FixedDepositCashApplicationOut,
    FixedDepositCashManagerDecision,
)
from app.schemas.fixed_deposit_cheque_workflow import (
    FixedDepositChequeClearanceDecision,
)
from app.services.fixed_deposit_cash_workflow_service import (
    _application_out,
    _review_rows,
    _workflow_stage,
)
from app.services.fixed_deposit_manager_decision_service import (
    decide_as_manager as decide_fd_as_manager,
)
from app.services.fixed_deposit_online_workflow_service import (
    _active_district_accountant_exists,
    _district_for_accountant,
)
from app.services.savings_cash_workflow_service import _branch_for_staff

logger = logging.getLogger(__name__)

_ACCOUNTANT_STAGES = {
    "cheque_accountant_pending",
    "online_accountant_pending",
    "online_accountant_forward_manager",
    "online_accountant_after_district",
}


def _pending_cheque_application(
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
            FixedDepositAccountApplication.payment_method == "cheque",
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
            "Pending Fixed Deposit cheque application not found in your office",
        )
    return application


def _reviews_by_application(
    db: Session,
    applications: list[FixedDepositAccountApplication],
) -> dict[int, list[FixedDepositApplicationReview]]:
    if not applications:
        return {}
    grouped: dict[int, list[FixedDepositApplicationReview]] = {}
    for review in (
        db.query(FixedDepositApplicationReview)
        .filter(
            FixedDepositApplicationReview.application_id.in_(
                [application.id for application in applications]
            )
        )
        .order_by(FixedDepositApplicationReview.id)
        .all()
    ):
        grouped.setdefault(review.application_id, []).append(review)
    return grouped


async def _list_at_stages(
    db: Session,
    applications: list[FixedDepositAccountApplication],
    stages: set[str],
) -> list[FixedDepositCashApplicationOut]:
    grouped = _reviews_by_application(db, applications)
    result = []
    for application in applications:
        reviews = grouped.get(application.id, [])
        if _workflow_stage(application, reviews) in stages:
            result.append(await _application_out(db, application, reviews))
    return result


def _branch_cheques(
    db: Session,
    staff: User,
    role_code: str,
) -> tuple[Office, list[FixedDepositAccountApplication]]:
    branch = _branch_for_staff(db, staff, role_code)
    applications = (
        db.query(FixedDepositAccountApplication)
        .filter(
            FixedDepositAccountApplication.branch_office_id == branch.id,
            FixedDepositAccountApplication.payment_method == "cheque",
            FixedDepositAccountApplication.application_status == "pending",
        )
        .order_by(
            FixedDepositAccountApplication.created_at,
            FixedDepositAccountApplication.id,
        )
        .all()
    )
    return branch, applications


async def list_accountant_pending(
    db: Session,
    accountant: User,
) -> list[FixedDepositCashApplicationOut]:
    _, applications = _branch_cheques(db, accountant, "BRANCH_ACCOUNTANT")
    return await _list_at_stages(db, applications, _ACCOUNTANT_STAGES)


async def _save_review(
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
            "Fixed Deposit cheque workflow changed concurrently; reload and retry",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save Fixed Deposit cheque workflow review")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save Fixed Deposit cheque workflow review",
        ) from exc
    return await _application_out(db, application, _review_rows(db, application.id))


async def review_clearance_as_accountant(
    db: Session,
    application_code: str,
    decision: FixedDepositChequeClearanceDecision,
    accountant: User,
) -> FixedDepositCashApplicationOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    application = _pending_cheque_application(
        db,
        application_code,
        branch_id=branch.id,
    )
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) not in {
        "cheque_accountant_pending",
        "online_accountant_pending",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cheque is not awaiting Branch Accountant clearance review",
        )
    return await _save_review(
        db,
        application,
        accountant,
        "online_accountant",
        decision.status,
        decision.note,
    )


async def list_district_pending(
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
            FixedDepositAccountApplication.payment_method == "cheque",
            FixedDepositAccountApplication.application_status == "pending",
        )
        .order_by(
            FixedDepositAccountApplication.created_at,
            FixedDepositAccountApplication.id,
        )
        .all()
    )
    return await _list_at_stages(
        db,
        applications,
        {"district_accountant_pending"},
    )


async def forward_to_district(
    db: Session,
    application_code: str,
    accountant: User,
) -> FixedDepositCashApplicationOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    district_id = branch.district_id
    if district_id is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Your branch has no district office assigned",
        )
    district = db.get(Office, district_id)
    if district is None or district.office_type != "district":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Your branch district assignment is invalid",
        )
    if not _active_district_accountant_exists(db, district.id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "No active District Accountant is assigned to this district",
        )
    application = _pending_cheque_application(
        db,
        application_code,
        branch_id=branch.id,
    )
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) not in {
        "cheque_accountant_pending",
        "online_accountant_pending",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only an uncleared cheque can be forwarded to the District Accountant",
        )
    return await _save_review(
        db,
        application,
        accountant,
        "district_forward",
        "forwarded_to_district",
        None,
    )


async def review_clearance_as_district_accountant(
    db: Session,
    application_code: str,
    decision: FixedDepositChequeClearanceDecision,
    accountant: User,
) -> FixedDepositCashApplicationOut:
    district = _district_for_accountant(db, accountant)
    application = _pending_cheque_application(
        db,
        application_code,
        district_id=district.id,
    )
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) != "district_accountant_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cheque is not awaiting District Accountant clearance review",
        )
    return await _save_review(
        db,
        application,
        accountant,
        "district_accountant",
        decision.status,
        decision.note,
    )


async def forward_to_manager(
    db: Session,
    application_code: str,
    accountant: User,
) -> FixedDepositCashApplicationOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    application = _pending_cheque_application(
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
            "Only a cleared cheque can be forwarded to the Branch Manager",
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
            "Cheque must be marked credited before forwarding to the Branch Manager",
        )
    return await _save_review(
        db,
        application,
        accountant,
        "branch_manager_forward",
        "forwarded_to_manager",
        None,
    )


async def list_manager_pending(
    db: Session,
    manager: User,
) -> list[FixedDepositCashApplicationOut]:
    _, applications = _branch_cheques(db, manager, "BRANCH_MANAGER")
    return await _list_at_stages(db, applications, {"manager_pending"})


async def decide_as_manager(
    db: Session,
    application_code: str,
    decision: FixedDepositCashManagerDecision,
    manager: User,
) -> FixedDepositCashApplicationOut:
    return await decide_fd_as_manager(
        db,
        application_code,
        decision,
        manager,
        payment_method="cheque",
    )
