import logging
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.account_application import FixedDepositAccountApplication
from app.models.fixed_deposit_account import FixedDepositAccount
from app.models.fixed_deposit_application_review import (
    FixedDepositApplicationReview,
)
from app.models.user import User
from app.schemas.fixed_deposit_cash_workflow import (
    FixedDepositCashApplicationOut,
    FixedDepositCashManagerDecision,
)
from app.services.account_number_service import generate_account_number
from app.services.fixed_deposit_savings_transfer_service import (
    post_savings_to_fd_transfer,
)
from app.services.fixed_deposit_cash_workflow_service import (
    _application_out,
    _locked_pending_application,
    _review_rows,
    _workflow_stage,
)
from app.services.savings_cash_workflow_service import _branch_for_staff

logger = logging.getLogger(__name__)


async def decide_as_manager(
    db: Session,
    application_code: str,
    decision: FixedDepositCashManagerDecision,
    manager: User,
    payment_method: str = "cash",
) -> FixedDepositCashApplicationOut:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    application = _locked_pending_application(
        db,
        application_code,
        branch.id,
        (payment_method,),
    )
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) != "manager_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Fixed Deposit application is not awaiting Branch Manager approval",
        )
    if decision.status == "approved":
        _validate_approval_reviews(application, reviews, payment_method)
        existing_account = (
            db.query(FixedDepositAccount)
            .filter(FixedDepositAccount.application_id == application.id)
            .first()
        )
        if existing_account:
            db.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "A Fixed Deposit account already exists for this application",
            )
        try:
            account_number = generate_account_number(
                db,
                application.branch_office_id,
                "fixed_deposit",
            )
        except HTTPException:
            db.rollback()
            raise
        fd_account = FixedDepositAccount(
            account_number=account_number,
            application_id=application.id,
            member_application_id=application.member_application_id,
            scheme_id=application.scheme_id,
            branch_office_id=application.branch_office_id,
            principal_amount=application.deposit_amount,
            auto_renewal_requested=application.auto_renewal_requested,
            opened_by_user_id=manager.id,
        )
        db.add(fd_account)
        if payment_method == "savings_transfer":
            try:
                db.flush()
                post_savings_to_fd_transfer(
                    db,
                    application,
                    fd_account,
                    manager,
                )
            except HTTPException:
                db.rollback()
                raise
        application.application_status = "approved"
    else:
        application.application_status = "rejected"

    db.add(
        FixedDepositApplicationReview(
            application_id=application.id,
            stage="manager",
            decision=decision.status,
            reviewed_by_user_id=manager.id,
            reviewed_at=datetime.utcnow(),
            note=decision.note.strip() if decision.note else None,
        )
    )
    try:
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Could not create the Fixed Deposit account because its number or "
            "application is already assigned",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save Fixed Deposit Manager decision")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save Fixed Deposit Manager decision",
        ) from exc
    db.refresh(application)
    return await _application_out(db, application, _review_rows(db, application.id))


def _validate_approval_reviews(
    application: FixedDepositAccountApplication,
    reviews: list[FixedDepositApplicationReview],
    payment_method: str,
) -> None:
    if payment_method in {"online", "cheque"}:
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
        if (
            latest_credit is None
            or latest_credit.decision != "credited"
            or not forwarded
        ):
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "A credited online payment must be forwarded before manager approval",
            )
        return

    accountant_review = next(
        (
            review
            for review in reversed(reviews)
            if review.stage == "accountant" and review.decision == "approved"
        ),
        None,
    )
    if accountant_review is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Branch Accountant approval is required before manager approval",
        )
