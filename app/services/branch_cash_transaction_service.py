from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.branch_cash_day import BranchCashDay, BranchCashTransaction
from app.models.branch_savings_withdrawal_limit import BranchSavingsWithdrawalLimit
from app.models.investment_enrollment import InvestmentEnrollment
from app.models.member_application import MemberApplication
from app.models.savings_account import SavingsAccount
from app.models.savings_scheme import SavingsScheme
from app.models.office import Office
from app.models.user import User
from app.schemas.branch_cash_day import (
    BranchCashSavingsTransactionCreate,
    BranchCashTransactionBulkCreate,
    BranchCashTransactionCreate,
    BranchCashTransactionDecision,
    BranchCashTransactionOut,
    CashierSavingsAccountLookupOut,
)
from app.services.branch_cash_day_common import (
    _add_audit,
    _accepted_opening_total,
    _branch_for_user,
    _commit,
    _open_day_for_branch,
    _verified_totals,
    _transaction_out,
    _transactions,
)
from app.services.investment_enrollment_service import record_daily_cash_payment
from app.services.object_storage_service import create_private_download_url


async def lookup_cashier_savings_account(
    db: Session,
    cashier: User,
    account_number: str,
) -> CashierSavingsAccountLookupOut:
    branch = _branch_for_user(db, cashier, "CASHIER")
    account = (
        db.query(SavingsAccount)
        .filter(
            SavingsAccount.account_number == account_number.strip(),
            SavingsAccount.branch_office_id == branch.id,
        )
        .first()
    )
    if account is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Savings account was not found in your branch",
        )
    member = db.get(MemberApplication, account.member_application_id)
    scheme = db.get(SavingsScheme, account.scheme_id)
    if not member or not member.member_code or not scheme:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Savings account references incomplete member or scheme details",
        )
    office = db.get(Office, account.branch_office_id)
    if office is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Savings account references a missing branch",
        )
    return CashierSavingsAccountLookupOut(
        savings_account_number=account.account_number,
        member_code=member.member_code,
        member_name=member.full_name,
        member_phone=member.phone,
        member_photo_url=(
            await create_private_download_url(member.member_photo_key)
            if member.member_photo_key
            else None
        ),
        member_signature_url=(
            await create_private_download_url(member.member_signature_key)
            if member.member_signature_key
            else None
        ),
        scheme_code=scheme.code,
        scheme_name=scheme.name,
        current_balance=account.balance,
        minimum_maintained_balance=scheme.minimum_maintained_balance,
        branch_code=office.code,
        opened_at=account.opened_at,
    )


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


def submit_cashier_savings_transaction(
    db: Session,
    cashier: User,
    cash_day_id: int,
    data: BranchCashSavingsTransactionCreate,
) -> BranchCashTransactionOut:
    branch = _branch_for_user(db, cashier, "CASHIER")
    cash_day = _open_day_for_branch(db, cash_day_id, branch.id, for_update=True)
    account = (
        db.query(SavingsAccount)
        .filter(
            SavingsAccount.account_number == data.savings_account_number,
            SavingsAccount.branch_office_id == branch.id,
        )
        .with_for_update()
        .first()
    )
    if account is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Savings account was not found in your branch",
        )
    if data.transaction_type == "withdrawal":
        (
            investment_collections,
            fixed_deposit_payments,
            savings_deposits,
            savings_withdrawals,
            member_registration_payments,
            share_purchase_payments,
        ) = _verified_totals(db, cash_day.id)
        cash_available = (
            _accepted_opening_total(db, cash_day)
            + investment_collections
            + fixed_deposit_payments
            + savings_deposits
            + member_registration_payments
            + share_purchase_payments
            - savings_withdrawals
        )
        if data.amount > cash_available:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                (
                    "Insufficient cash in the current branch cash drawer. "
                    f"Available: {cash_available:.2f}; required: {data.amount:.2f}. "
                    "Ask the Branch Accountant to assign additional cash and have "
                    "the Cashier accept it before retrying the withdrawal."
                ),
            )
        member = (
            db.query(MemberApplication)
            .filter(MemberApplication.id == account.member_application_id)
            .with_for_update()
            .first()
        )
        if member is None:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings account references a missing member",
            )
        withdrawal_limit = (
            db.query(BranchSavingsWithdrawalLimit)
            .filter(BranchSavingsWithdrawalLimit.branch_office_id == branch.id)
            .first()
        )
        if withdrawal_limit is not None:
            already_withdrawn = (
                db.query(
                    func.coalesce(func.sum(BranchCashTransaction.amount), 0)
                )
                .join(
                    BranchCashDay,
                    BranchCashDay.id == BranchCashTransaction.cash_day_id,
                )
                .join(
                    SavingsAccount,
                    SavingsAccount.id == BranchCashTransaction.savings_account_id,
                )
                .filter(
                    BranchCashDay.branch_office_id == branch.id,
                    BranchCashDay.business_date == cash_day.business_date,
                    BranchCashTransaction.transaction_type == "withdrawal",
                    BranchCashTransaction.status == "verified",
                    SavingsAccount.member_application_id == member.id,
                )
                .scalar()
            )
            already_withdrawn = Decimal(already_withdrawn or 0)
            remaining = withdrawal_limit.daily_limit - already_withdrawn
            if already_withdrawn + data.amount > withdrawal_limit.daily_limit:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    (
                        "Daily Savings withdrawal limit exceeded. "
                        f"Limit: {withdrawal_limit.daily_limit:.2f}; "
                        f"already withdrawn: {already_withdrawn:.2f}; "
                        f"remaining: {max(remaining, Decimal('0.00')):.2f}."
                    ),
                )
    if data.transaction_type == "deposit":
        account.balance += data.amount
    else:
        scheme = db.get(SavingsScheme, account.scheme_id)
        if scheme is None:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings account references a missing scheme",
            )
        resulting_balance = account.balance - data.amount
        if resulting_balance < scheme.minimum_maintained_balance:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Withdrawal would reduce the Savings balance below the scheme minimum",
            )
        account.balance = resulting_balance

    transaction = BranchCashTransaction(
        transaction_code=f"BCT-{uuid4().hex[:24].upper()}",
        cash_day_id=cash_day.id,
        savings_account_id=account.id,
        transaction_type=data.transaction_type,
        amount=data.amount,
        source_type="cashier",
        status="verified",
        reference=data.reference,
        note=data.note,
        submitted_by_user_id=cashier.id,
        submitted_at=datetime.utcnow(),
        reviewed_by_user_id=cashier.id,
        reviewed_at=datetime.utcnow(),
        balance_after=account.balance,
    )
    db.add(transaction)
    db.flush()
    _add_audit(
        db,
        cash_day,
        cashier,
        "transaction_verified",
        data.note,
        transaction,
    )
    _commit(db, "Could not record Cashier Savings transaction")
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
