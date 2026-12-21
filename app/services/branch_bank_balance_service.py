import logging
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, aliased

from app.core.access import is_office_active
from app.models.branch_bank_balance import (
    BranchBankAccount,
    BranchBankCredit,
    BranchBankOutflow,
    BranchBankTransaction,
)
from app.models.office import Office
from app.models.role import Role
from app.models.user import User
from app.schemas.branch_bank_balance import (
    BranchBankBalanceOut,
    BranchBankCreditCreate,
    BranchBankCreditOut,
    BranchBankOutflowOut,
    BranchBankTransactionOut,
)

logger = logging.getLogger(__name__)
_ZERO = Decimal("0.00")
_BUSINESS_TIMEZONE = ZoneInfo("Asia/Kolkata")


def _branch_by_code(db: Session, branch_code: str) -> Office:
    normalized_code = branch_code.strip().upper()
    if not normalized_code:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "branch_code cannot be blank",
        )
    branch = (
        db.query(Office)
        .filter(
            Office.code == normalized_code,
            Office.office_type == "branch",
        )
        .first()
    )
    if branch is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Branch not found")
    if not is_office_active(db, branch.id):
        raise HTTPException(status.HTTP_409_CONFLICT, "Branch is not active")
    return branch


def _staff_branch(db: Session, user: User, role_code: str) -> Office:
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


def _balance_out(
    db: Session,
    branch: Office,
    limit: int,
    offset: int,
) -> BranchBankBalanceOut:
    submitter = aliased(User)
    reviewer = aliased(User)
    outflows_query = (
        db.query(
            BranchBankOutflow,
            BranchBankTransaction.balance_after,
            submitter.full_name,
            reviewer.full_name,
        )
        .outerjoin(
            BranchBankTransaction,
            BranchBankTransaction.id == BranchBankOutflow.bank_transaction_id,
        )
        .join(submitter, submitter.id == BranchBankOutflow.submitted_by_user_id)
        .outerjoin(reviewer, reviewer.id == BranchBankOutflow.reviewed_by_user_id)
        .filter(BranchBankOutflow.branch_office_id == branch.id)
    )
    total_bank_outflows = outflows_query.count()
    outflow_rows = (
        outflows_query.order_by(
            BranchBankOutflow.business_date.desc(),
            BranchBankOutflow.submitted_at.desc(),
            BranchBankOutflow.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    bank_outflows = [
        BranchBankOutflowOut(
            id=outflow.id,
            bank_transaction_id=outflow.bank_transaction_id,
            transaction_type=outflow.transaction_type,
            amount=outflow.amount,
            status=outflow.status,
            destination_account_number=outflow.destination_account_number,
            utr_number=outflow.utr_number,
            payee_name=outflow.payee_name,
            description=outflow.description,
            business_date=outflow.business_date,
            submitted_by_user_id=outflow.submitted_by_user_id,
            submitted_by_name=submitted_by_name,
            submitted_at=outflow.submitted_at,
            reviewed_by_user_id=outflow.reviewed_by_user_id,
            reviewed_by_name=reviewed_by_name,
            reviewed_at=outflow.reviewed_at,
            review_note=outflow.review_note,
            bank_balance_after=balance_after,
            payment_proof_endpoint=(
                f"/branch-bank-balance/outflows/{outflow.id}/payment-proof"
                if outflow.payment_proof_key is not None
                else None
            ),
        )
        for outflow, balance_after, submitted_by_name, reviewed_by_name in outflow_rows
    ]
    account = (
        db.query(BranchBankAccount)
        .filter(BranchBankAccount.branch_office_id == branch.id)
        .first()
    )
    if account is None:
        return BranchBankBalanceOut(
            branch_code=branch.code,
            branch_name=branch.name,
            current_balance=_ZERO,
            total_credits=0,
            limit=limit,
            offset=offset,
            credits=[],
            total_transactions=0,
            transactions=[],
            total_bank_outflows=total_bank_outflows,
            bank_outflows=bank_outflows,
        )

    credits_query = (
        db.query(BranchBankCredit, User.full_name)
        .join(User, User.id == BranchBankCredit.credited_by_user_id)
        .filter(BranchBankCredit.branch_bank_account_id == account.id)
    )
    total_credits = credits_query.count()
    rows = (
        credits_query.order_by(
            BranchBankCredit.created_at.desc(),
            BranchBankCredit.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    transactions_query = (
        db.query(BranchBankTransaction, User.full_name)
        .join(User, User.id == BranchBankTransaction.actor_user_id)
        .filter(BranchBankTransaction.branch_bank_account_id == account.id)
    )
    total_transactions = transactions_query.count()
    transaction_rows = (
        transactions_query.order_by(
            BranchBankTransaction.created_at.desc(),
            BranchBankTransaction.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    return BranchBankBalanceOut(
        branch_code=branch.code,
        branch_name=branch.name,
        current_balance=account.balance,
        total_credits=total_credits,
        limit=limit,
        offset=offset,
        credits=[
            BranchBankCreditOut(
                id=credit.id,
                amount=credit.amount,
                balance_after=credit.balance_after,
                credited_by_user_id=credit.credited_by_user_id,
                credited_by_name=credited_by_name,
                credited_at=credit.created_at,
                note=credit.note,
            )
            for credit, credited_by_name in rows
        ],
        total_transactions=total_transactions,
        transactions=[
            BranchBankTransactionOut(
                id=transaction.id,
                cash_day_id=transaction.cash_day_id,
                transaction_type=transaction.transaction_type,
                direction=transaction.direction,
                amount=transaction.amount,
                balance_after=transaction.balance_after,
                business_date=transaction.business_date,
                actor_user_id=transaction.actor_user_id,
                actor_name=actor_name,
                occurred_at=transaction.created_at,
                note=transaction.note,
            )
            for transaction, actor_name in transaction_rows
        ],
        total_bank_outflows=total_bank_outflows,
        bank_outflows=bank_outflows,
    )


def record_bank_movement(
    db: Session,
    branch: Office,
    amount: Decimal,
    direction: str,
    transaction_type: str,
    actor: User,
    business_date: date,
    source_type: str,
    source_id: int,
    cash_day_id: int | None = None,
    note: str | None = None,
) -> BranchBankTransaction:
    db.query(Office).filter(Office.id == branch.id).with_for_update().first()
    account = (
        db.query(BranchBankAccount)
        .filter(BranchBankAccount.branch_office_id == branch.id)
        .with_for_update()
        .first()
    )
    if account is None:
        if direction == "debit" and amount > 0:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Insufficient branch bank balance for this cash allocation",
            )
        account = BranchBankAccount(
            branch_office_id=branch.id,
            balance=_ZERO,
        )
        db.add(account)
        db.flush()

    if direction == "debit":
        if account.balance < amount:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                (
                    "Insufficient branch bank balance. "
                    f"Available: {account.balance:.2f}; required: {amount:.2f}."
                ),
            )
        account.balance -= amount
    elif direction == "credit":
        account.balance += amount
    else:
        raise ValueError(f"Unsupported branch bank movement direction: {direction}")

    account.updated_at = datetime.utcnow()
    transaction = BranchBankTransaction(
        branch_bank_account_id=account.id,
        cash_day_id=cash_day_id,
        source_type=source_type,
        source_id=source_id,
        transaction_type=transaction_type,
        direction=direction,
        amount=amount,
        balance_after=account.balance,
        business_date=business_date,
        actor_user_id=actor.id,
        note=note,
        created_at=datetime.utcnow(),
    )
    db.add(transaction)
    db.flush()
    return transaction


def current_branch_bank_balance(db: Session, branch_id: int) -> Decimal:
    account = (
        db.query(BranchBankAccount)
        .filter(BranchBankAccount.branch_office_id == branch_id)
        .first()
    )
    return account.balance if account is not None else _ZERO


def credit_branch_bank_account(
    db: Session,
    branch_code: str,
    data: BranchBankCreditCreate,
    super_admin: User,
) -> BranchBankBalanceOut:
    branch = _branch_by_code(db, branch_code)
    # Lock the branch row as the serialization point, including first-time credits.
    db.query(Office).filter(Office.id == branch.id).with_for_update().first()
    account = (
        db.query(BranchBankAccount)
        .filter(BranchBankAccount.branch_office_id == branch.id)
        .with_for_update()
        .first()
    )
    if account is None:
        account = BranchBankAccount(
            branch_office_id=branch.id,
            balance=_ZERO,
        )
        db.add(account)

    try:
        db.flush()
        account.balance += data.amount
        account.updated_at = datetime.utcnow()
        credit = BranchBankCredit(
            branch_bank_account_id=account.id,
            amount=data.amount,
            balance_after=account.balance,
            credited_by_user_id=super_admin.id,
            note=data.note,
        )
        db.add(credit)
        db.flush()
        db.add(
            BranchBankTransaction(
                branch_bank_account_id=account.id,
                source_type="super_admin_credit",
                source_id=credit.id,
                transaction_type="super_admin_credit",
                direction="credit",
                amount=data.amount,
                balance_after=account.balance,
                business_date=datetime.now(_BUSINESS_TIMEZONE).date(),
                actor_user_id=super_admin.id,
                note=data.note,
            )
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        logger.exception("Concurrent branch bank credit could not be saved")
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Branch bank balance changed concurrently; retry the credit",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save branch bank credit")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save branch bank credit",
        ) from exc
    return _balance_out(db, branch, limit=50, offset=0)


def get_super_admin_branch_bank_balance(
    db: Session,
    branch_code: str,
    limit: int,
    offset: int,
) -> BranchBankBalanceOut:
    branch = _branch_by_code(db, branch_code)
    return _balance_out(db, branch, limit, offset)


def get_staff_branch_bank_balance(
    db: Session,
    user: User,
    role_code: str,
    limit: int,
    offset: int,
) -> BranchBankBalanceOut:
    branch = _staff_branch(db, user, role_code)
    return _balance_out(db, branch, limit, offset)
