import logging
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.branch_cash_day import (
    BranchCashDay,
    BranchCashTransaction,
)
from app.models.user import User
from app.services.branch_cash_day_common import _add_audit, _business_today

logger = logging.getLogger(__name__)


def record_cashier_workflow_payment(
    db: Session,
    cashier: User,
    branch_id: int,
    transaction_type: str,
    amount: Decimal,
    reference: str,
    note: str | None,
    *,
    member_application_id: int | None = None,
    share_id: int | None = None,
    savings_application_id: int | None = None,
    investment_enrollment_id: int | None = None,
    fixed_deposit_application_id: int | None = None,
) -> BranchCashTransaction:
    cash_day = (
        db.query(BranchCashDay)
        .filter(
            BranchCashDay.branch_office_id == branch_id,
            BranchCashDay.business_date == _business_today(),
        )
        .with_for_update()
        .first()
    )
    if cash_day is None or cash_day.status != "open":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Today's cash register must be opened and accepted before receiving cash",
        )

    target_ids = [
        member_application_id,
        share_id,
        savings_application_id,
        investment_enrollment_id,
        fixed_deposit_application_id,
    ]
    if sum(target_id is not None for target_id in target_ids) != 1:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Cash receipt must reference exactly one workflow record",
        )
    for column, target_id in (
        (BranchCashTransaction.member_application_id, member_application_id),
        (BranchCashTransaction.share_id, share_id),
        (BranchCashTransaction.savings_application_id, savings_application_id),
        (
            BranchCashTransaction.fixed_deposit_application_id,
            fixed_deposit_application_id,
        ),
    ):
        if target_id is not None and db.query(BranchCashTransaction.id).filter(
            column == target_id
        ).first():
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "This workflow's cash receipt is already recorded in the daily cash register",
            )

    now = datetime.utcnow()
    transaction = BranchCashTransaction(
        transaction_code=f"BCT-{uuid4().hex[:24].upper()}",
        cash_day_id=cash_day.id,
        investment_enrollment_id=investment_enrollment_id,
        member_application_id=member_application_id,
        share_id=share_id,
        savings_application_id=savings_application_id,
        fixed_deposit_application_id=fixed_deposit_application_id,
        transaction_type=transaction_type,
        amount=amount,
        source_type="cashier",
        status="verified",
        reference=reference,
        note=note.strip() if note and note.strip() else None,
        submitted_by_user_id=cashier.id,
        submitted_at=now,
        reviewed_by_user_id=cashier.id,
        reviewed_at=now,
    )
    db.add(transaction)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This workflow's cash receipt is already recorded; refresh and retry",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not record Cashier workflow receipt")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not record the Cashier workflow receipt",
        ) from exc
    _add_audit(
        db,
        cash_day,
        cashier,
        "transaction_verified",
        transaction.note or f"Cashier received {transaction_type}",
        transaction,
    )
    return transaction
