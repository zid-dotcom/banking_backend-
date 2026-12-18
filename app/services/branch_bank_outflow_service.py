import logging
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.branch_bank_balance import BranchBankOutflow
from app.models.branch_cash_day import BranchCashDay
from app.models.office import Office
from app.models.user import User
from app.schemas.branch_bank_balance import (
    BranchBankOutflowCreate,
    BranchBankOutflowOut,
)
from app.services.branch_bank_balance_service import record_bank_movement
from app.services.branch_cash_day_common import _branch_for_user, _business_today

logger = logging.getLogger(__name__)


def submit_branch_bank_outflow(
    db: Session,
    accountant: User,
    data: BranchBankOutflowCreate,
) -> BranchBankOutflowOut:
    branch = _branch_for_user(db, accountant, "BRANCH_ACCOUNTANT")
    db.query(Office).filter(Office.id == branch.id).with_for_update().first()

    pending_cash_day = (
        db.query(BranchCashDay)
        .filter(
            BranchCashDay.branch_office_id == branch.id,
            BranchCashDay.status.in_(
                ("awaiting_cashier", "open", "awaiting_accountant")
            ),
        )
        .order_by(BranchCashDay.business_date)
        .with_for_update()
        .first()
    )
    if pending_cash_day is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            (
                "Close the pending cash day before submitting a bank outflow. "
                f"Pending date: {pending_cash_day.business_date}."
            ),
        )

    submitted_at = datetime.utcnow()
    business_date = _business_today()
    outflow = BranchBankOutflow(
        branch_office_id=branch.id,
        transaction_type=data.transaction_type,
        amount=data.amount,
        destination_account_number=data.destination_account_number,
        utr_number=data.utr_number,
        payee_name=data.payee_name,
        description=data.description,
        business_date=business_date,
        submitted_by_user_id=accountant.id,
        submitted_at=submitted_at,
    )
    db.add(outflow)

    try:
        db.flush()
        bank_transaction = record_bank_movement(
            db,
            branch,
            data.amount,
            "debit",
            data.transaction_type,
            accountant,
            business_date,
            "accountant_bank_outflow",
            outflow.id,
            note=data.description,
        )
        outflow.bank_transaction_id = bank_transaction.id
        response = BranchBankOutflowOut(
            id=outflow.id,
            bank_transaction_id=bank_transaction.id,
            transaction_type=outflow.transaction_type,
            amount=outflow.amount,
            destination_account_number=outflow.destination_account_number,
            utr_number=outflow.utr_number,
            payee_name=outflow.payee_name,
            description=outflow.description,
            business_date=outflow.business_date,
            submitted_by_user_id=outflow.submitted_by_user_id,
            submitted_by_name=accountant.full_name,
            submitted_at=outflow.submitted_at,
            bank_balance_after=bank_transaction.balance_after,
        )
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        logger.exception("Branch bank outflow conflicted with an existing record")
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Branch bank outflow could not be recorded; refresh and retry",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save branch bank outflow")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save branch bank outflow",
        ) from exc
    return response
