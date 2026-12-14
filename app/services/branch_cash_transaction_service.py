from datetime import datetime
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.branch_cash_day import BranchCashTransaction
from app.models.investment_enrollment import InvestmentEnrollment
from app.models.user import User
from app.schemas.branch_cash_day import (
    BranchCashTransactionBulkCreate,
    BranchCashTransactionCreate,
    BranchCashTransactionDecision,
    BranchCashTransactionOut,
)
from app.services.branch_cash_day_common import (
    _add_audit,
    _branch_for_user,
    _commit,
    _open_day_for_branch,
    _transaction_out,
    _transactions,
)
from app.services.investment_enrollment_service import record_daily_cash_payment


def _investment_for_transaction(
    db: Session,
    branch_id: int,
    application_code: str,
) -> InvestmentEnrollment:
    enrollment = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.application_code == application_code.strip().upper(),
            InvestmentEnrollment.branch_office_id == branch_id,
            InvestmentEnrollment.application_status == "approved",
        )
        .with_for_update()
        .first()
    )
    if enrollment is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Approved investment enrollment was not found in your branch",
        )
    return enrollment


def _new_transaction(
    cash_day_id: int,
    enrollment: InvestmentEnrollment,
    actor: User,
    data: BranchCashTransactionCreate,
    source_type: str,
    transaction_status: str,
) -> BranchCashTransaction:
    return BranchCashTransaction(
        transaction_code=f"BCT-{uuid4().hex[:24].upper()}",
        cash_day_id=cash_day_id,
        investment_enrollment_id=enrollment.id,
        transaction_type="investment_payment",
        amount=data.amount,
        source_type=source_type,
        status=transaction_status,
        reference=data.reference,
        note=data.note,
        submitted_by_user_id=actor.id,
        submitted_at=datetime.utcnow(),
    )


def submit_cashier_transaction(
    db: Session,
    cashier: User,
    cash_day_id: int,
    data: BranchCashTransactionCreate,
) -> BranchCashTransactionOut:
    branch = _branch_for_user(db, cashier, "CASHIER")
    cash_day = _open_day_for_branch(db, cash_day_id, branch.id, for_update=True)
    enrollment = _investment_for_transaction(
        db,
        branch.id,
        data.investment_application_code,
    )
    transaction = _new_transaction(
        cash_day.id,
        enrollment,
        cashier,
        data,
        "cashier",
        "verified",
    )
    transaction.reviewed_by_user_id = cashier.id
    transaction.reviewed_at = datetime.utcnow()
    db.add(transaction)
    db.flush()
    record_daily_cash_payment(
        db,
        enrollment.id,
        branch.id,
        transaction.id,
        transaction.amount,
        cashier,
    )
    _add_audit(
        db,
        cash_day,
        cashier,
        "transaction_verified",
        data.note,
        transaction,
    )
    _commit(db, "Could not record Cashier investment collection")
    return _transaction_out(db, transaction)


def submit_agent_bulk_transactions(
    db: Session,
    agent: User,
    cash_day_id: int,
    data: BranchCashTransactionBulkCreate,
) -> list[BranchCashTransactionOut]:
    branch = _branch_for_user(db, agent, "COLLECTION_AGENT")
    cash_day = _open_day_for_branch(db, cash_day_id, branch.id)
    results: list[BranchCashTransaction] = []
    for item in data.transactions:
        enrollment = _investment_for_transaction(
            db,
            branch.id,
            item.investment_application_code,
        )
        transaction = _new_transaction(
            cash_day.id,
            enrollment,
            agent,
            item,
            "collection_agent",
            "pending_cashier",
        )
        db.add(transaction)
        db.flush()
        _add_audit(
            db,
            cash_day,
            agent,
            "transaction_submitted",
            item.note,
            transaction,
        )
        results.append(transaction)
    _commit(db, "Could not submit Collection Agent investment collections")
    return [_transaction_out(db, transaction) for transaction in results]


def list_pending_transactions(
    db: Session,
    cashier: User,
    cash_day_id: int,
) -> list[BranchCashTransactionOut]:
    branch = _branch_for_user(db, cashier, "CASHIER")
    _open_day_for_branch(
        db,
        cash_day_id,
        branch.id,
        require_today=False,
    )
    transactions = [
        transaction
        for transaction in _transactions(db, cash_day_id)
        if transaction.source_type == "collection_agent"
        and transaction.status == "pending_cashier"
    ]
    return [_transaction_out(db, transaction) for transaction in transactions]


def decide_agent_transaction(
    db: Session,
    cashier: User,
    cash_day_id: int,
    transaction_id: int,
    data: BranchCashTransactionDecision,
) -> BranchCashTransactionOut:
    branch = _branch_for_user(db, cashier, "CASHIER")
    cash_day = _open_day_for_branch(
        db,
        cash_day_id,
        branch.id,
        for_update=True,
        require_today=False,
    )
    transaction = (
        db.query(BranchCashTransaction)
        .filter(
            BranchCashTransaction.id == transaction_id,
            BranchCashTransaction.cash_day_id == cash_day.id,
            BranchCashTransaction.source_type == "collection_agent",
            BranchCashTransaction.transaction_type == "investment_payment",
        )
        .with_for_update()
        .first()
    )
    if transaction is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Collection transaction not found",
        )
    if transaction.status != "pending_cashier":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Collection transaction has already been reviewed",
        )
    transaction.reviewed_by_user_id = cashier.id
    transaction.reviewed_at = datetime.utcnow()
    if data.decision == "verified":
        transaction.status = "verified"
        record_daily_cash_payment(
            db,
            transaction.investment_enrollment_id,
            branch.id,
            transaction.id,
            transaction.amount,
            cashier,
        )
        event_type = "transaction_verified"
    else:
        transaction.status = "rejected"
        event_type = "transaction_rejected"
    _add_audit(
        db,
        cash_day,
        cashier,
        event_type,
        data.note,
        transaction,
    )
    _commit(db, "Could not save Cashier investment collection decision")
    return _transaction_out(db, transaction)


def list_agent_transactions(
    db: Session,
    agent: User,
    cash_day_id: int,
) -> list[BranchCashTransactionOut]:
    branch = _branch_for_user(db, agent, "COLLECTION_AGENT")
    cash_day = _open_day_for_branch(
        db,
        cash_day_id,
        branch.id,
        require_today=False,
    )
    transactions = (
        db.query(BranchCashTransaction)
        .filter(
            BranchCashTransaction.cash_day_id == cash_day.id,
            BranchCashTransaction.submitted_by_user_id == agent.id,
            BranchCashTransaction.transaction_type == "investment_payment",
        )
        .order_by(BranchCashTransaction.submitted_at, BranchCashTransaction.id)
        .all()
    )
    return [_transaction_out(db, transaction) for transaction in transactions]
