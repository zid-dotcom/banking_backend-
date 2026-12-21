import logging
from datetime import datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.investment_enrollment import (
    InvestmentEnrollment,
    InvestmentEnrollmentPayment,
    InvestmentEnrollmentReview,
)
from app.models.user import User
from app.schemas.investment_enrollment import (
    InvestmentEnrollmentAccountantDecision,
    InvestmentEnrollmentCashierDecision,
    InvestmentEnrollmentManagerDecision,
    InvestmentEnrollmentOut,
)
from app.services.account_number_service import generate_account_number
from app.services.branch_cash_workflow_receipt_service import record_cashier_workflow_payment
from app.services.cost_centre_service import lock_cost_centre_for_branch
from app.services.investment_enrollment_shared_service import (
    _branch_for_staff,
    _enrollment_out,
    _review_rows,
    _save_review,
    _workflow_stage,
)

logger = logging.getLogger(__name__)


def _pending_enrollment(
    db: Session,
    application_code: str,
    branch_id: int,
) -> InvestmentEnrollment:
    enrollment = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.application_code == application_code,
            InvestmentEnrollment.branch_office_id == branch_id,
            InvestmentEnrollment.application_status == "pending",
        )
        .with_for_update()
        .first()
    )
    if not enrollment:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Pending investment enrollment not found in your branch",
        )
    return enrollment


def record_daily_cash_payment(
    db: Session,
    enrollment_id: int,
    branch_id: int,
    cash_transaction_id: int,
    amount: Decimal,
    cashier: User,
) -> None:
    enrollment = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.id == enrollment_id,
            InvestmentEnrollment.branch_office_id == branch_id,
            InvestmentEnrollment.application_status == "approved",
        )
        .with_for_update()
        .first()
    )
    if enrollment is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only approved investment enrollments can receive collections",
        )
    db.add(
        InvestmentEnrollmentPayment(
            enrollment_id=enrollment.id,
            branch_cash_transaction_id=cash_transaction_id,
            amount=amount,
            received_by_user_id=cashier.id,
            received_at=datetime.utcnow(),
        )
    )


def review_cash_receipt(
    db: Session,
    application_code: str,
    decision: InvestmentEnrollmentCashierDecision,
    cashier: User,
) -> InvestmentEnrollmentOut:
    branch = _branch_for_staff(db, cashier, "CASHIER")
    enrollment = _pending_enrollment(db, application_code, branch.id)
    reviews = _review_rows(db, enrollment.id)
    if _workflow_stage(enrollment, reviews) != "cashier_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Investment enrollment is not awaiting cashier receipt",
        )
    if decision.status == "received":
        try:
            lock_cost_centre_for_branch(db, branch.id)
        except HTTPException:
            db.rollback()
            raise
        record_cashier_workflow_payment(
            db,
            cashier,
            branch.id,
            "investment_enrollment_payment",
            enrollment.installment_amount,
            enrollment.application_code,
            decision.note,
            investment_enrollment_id=enrollment.id,
        )
    return _save_review(
        db,
        enrollment,
        cashier,
        "cashier",
        decision.status,
        decision.note,
    )


def review_cash_as_accountant(
    db: Session,
    application_code: str,
    decision: InvestmentEnrollmentAccountantDecision,
    accountant: User,
) -> InvestmentEnrollmentOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    enrollment = _pending_enrollment(db, application_code, branch.id)
    reviews = _review_rows(db, enrollment.id)
    if _workflow_stage(enrollment, reviews) != "accountant_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Investment enrollment is not awaiting Branch Accountant review",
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
            "The staff member who received the cash cannot approve it",
        )
    return _save_review(
        db,
        enrollment,
        accountant,
        "accountant",
        decision.status,
        decision.note,
    )


def decide_as_manager(
    db: Session,
    application_code: str,
    decision: InvestmentEnrollmentManagerDecision,
    manager: User,
) -> InvestmentEnrollmentOut:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    enrollment = _pending_enrollment(db, application_code, branch.id)
    reviews = _review_rows(db, enrollment.id)
    if _workflow_stage(enrollment, reviews) != "manager_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Investment enrollment is not awaiting Branch Manager approval",
        )
    if decision.status == "rejected":
        enrollment.application_status = "rejected"
        enrollment.rejection_reason = decision.note.strip()
    else:
        if enrollment.payment_method == "online":
            latest_credit = next(
                (
                    review
                    for review in reversed(reviews)
                    if review.stage in {"online_accountant", "district_accountant"}
                ),
                None,
            )
            forwarded = any(
                review.stage == "branch_manager_forward"
                and review.decision == "forwarded_to_manager"
                for review in reviews
            )
            if not latest_credit or latest_credit.decision != "credited" or not forwarded:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "A credited online payment must be forwarded before manager approval",
                )
        else:
            accountant_review = next(
                (
                    review
                    for review in reversed(reviews)
                    if review.stage == "accountant"
                    and review.decision == "approved"
                ),
                None,
            )
            if accountant_review is None:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "Branch Accountant approval is required before manager approval",
                )
        if enrollment.account_number is not None:
            db.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "An investment account number already exists for this enrollment",
            )
        try:
            enrollment.account_number = generate_account_number(
                db,
                enrollment.branch_office_id,
                "investment",
            )
        except HTTPException:
            db.rollback()
            raise
        enrollment.application_status = "approved"

    db.add(
        InvestmentEnrollmentReview(
            enrollment_id=enrollment.id,
            stage="manager",
            decision=decision.status,
            reviewed_by_user_id=manager.id,
            reviewed_at=datetime.utcnow(),
            note=decision.note.strip() if decision.note else None,
        )
    )
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Investment manager decision conflicts with existing account data; "
            "no changes were saved",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save investment enrollment manager decision")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save investment enrollment manager decision",
        ) from exc
    db.refresh(enrollment)
    return _enrollment_out(db, enrollment, _review_rows(db, enrollment.id))
