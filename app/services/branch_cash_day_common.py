import logging
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import and_, func, or_
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session, aliased

from app.core.access import is_office_active
from app.models.branch_cash_day import (
    BranchCashDay,
    BranchCashDayAudit,
    BranchCashTransaction,
)
from app.models.branch_bank_balance import (
    BranchBankAccount,
    BranchBankOutflow,
    BranchBankTransaction,
    BranchCashDayAdditionalOpening,
)
from app.models.account_application import (
    FixedDepositAccountApplication,
    SavingsAccountApplication,
)
from app.models.deposit_scheme import DepositScheme
from app.models.investment_enrollment import InvestmentEnrollment
from app.models.investment_scheme import InvestmentScheme
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.role import Role
from app.models.savings_account import SavingsAccount
from app.models.savings_scheme import SavingsScheme
from app.models.share import Share
from app.models.user import User
from app.schemas.branch_cash_day import (
    BranchCashDayAdditionalOpeningOut,
    BranchCashDayOut,
    BranchCashDayOpeningAllocationOut,
    BranchCashDayReportOut,
    BranchCashTransactionOut,
    BranchCashTransactionTypeSummaryOut,
)
from app.schemas.branch_bank_balance import (
    BranchBankOutflowOut,
    BranchBankTransactionOut,
)
from app.services.fixed_deposit_savings_transfer_service import (
    transfer_entries_for_day,
)

logger = logging.getLogger(__name__)
_BUSINESS_TIMEZONE = ZoneInfo("Asia/Kolkata")
_MONEY_ZERO = Decimal("0.00")


def _business_today() -> date:
    return datetime.now(_BUSINESS_TIMEZONE).date()


def _branch_for_user(db: Session, user: User, role_code: str) -> Office:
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


def _actor_name(db: Session, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Cash-day record references a missing user",
        )
    return user.full_name


def _add_audit(
    db: Session,
    cash_day: BranchCashDay,
    actor: User,
    event_type: str,
    note: str | None = None,
    transaction: BranchCashTransaction | None = None,
) -> None:
    db.add(
        BranchCashDayAudit(
            cash_day_id=cash_day.id,
            transaction_id=transaction.id if transaction else None,
            event_type=event_type,
            actor_user_id=actor.id,
            occurred_at=datetime.utcnow(),
            note=note.strip() if note and note.strip() else None,
        )
    )


def _transactions(db: Session, cash_day_id: int) -> list[BranchCashTransaction]:
    return (
        db.query(BranchCashTransaction)
        .filter(BranchCashTransaction.cash_day_id == cash_day_id)
        .order_by(BranchCashTransaction.submitted_at, BranchCashTransaction.id)
        .all()
    )


def _verified_totals(
    db: Session,
    cash_day_id: int,
) -> tuple[Decimal, Decimal, Decimal, Decimal, Decimal, Decimal]:
    investment_collections = _MONEY_ZERO
    fixed_deposit_payments = _MONEY_ZERO
    savings_deposits = _MONEY_ZERO
    savings_withdrawals = _MONEY_ZERO
    member_registration_payments = _MONEY_ZERO
    share_purchase_payments = _MONEY_ZERO
    for transaction in _transactions(db, cash_day_id):
        if transaction.status != "verified":
            continue
        if transaction.transaction_type in {
            "investment_payment",
            "investment_enrollment_payment",
        }:
            investment_collections += transaction.amount
        elif transaction.transaction_type == "fixed_deposit_payment":
            fixed_deposit_payments += transaction.amount
        elif transaction.transaction_type in {"deposit", "savings_opening_payment"}:
            savings_deposits += transaction.amount
        elif transaction.transaction_type == "withdrawal":
            savings_withdrawals += transaction.amount
        elif transaction.transaction_type == "member_registration_payment":
            member_registration_payments += transaction.amount
        elif transaction.transaction_type == "share_purchase_payment":
            share_purchase_payments += transaction.amount
    return (
        investment_collections,
        fixed_deposit_payments,
        savings_deposits,
        savings_withdrawals,
        member_registration_payments,
        share_purchase_payments,
    )


def _accepted_opening_total(
    db: Session,
    cash_day: BranchCashDay,
) -> Decimal:
    initial_amount = (
        cash_day.opening_amount or _MONEY_ZERO
        if cash_day.opening_accepted_at is not None
        else _MONEY_ZERO
    )
    additional_amount = (
        db.query(func.coalesce(func.sum(BranchCashDayAdditionalOpening.amount), 0))
        .filter(
            BranchCashDayAdditionalOpening.cash_day_id == cash_day.id,
            BranchCashDayAdditionalOpening.status == "accepted",
        )
        .scalar()
    )
    return initial_amount + Decimal(additional_amount or 0)


def _opening_allocations_out(
    db: Session,
    cash_day: BranchCashDay,
) -> list[BranchCashDayOpeningAllocationOut]:
    allocations = []
    initial_transaction = (
        db.query(BranchBankTransaction)
        .filter(
            BranchBankTransaction.source_type == "cash_day_opening",
            BranchBankTransaction.source_id == cash_day.id,
        )
        .first()
    )
    if cash_day.opening_amount is not None:
        allocations.append(
            BranchCashDayOpeningAllocationOut(
                allocation_type="initial",
                allocation_id=cash_day.id,
                amount=cash_day.opening_amount,
                status=(
                    "accepted"
                    if cash_day.opening_accepted_at is not None
                    else "awaiting_cashier"
                ),
                submitted_by_user_id=cash_day.opening_submitted_by_user_id,
                submitted_by_name=_actor_name(
                    db,
                    cash_day.opening_submitted_by_user_id,
                ),
                submitted_at=cash_day.opening_submitted_at,
                accepted_by_user_id=cash_day.opening_accepted_by_user_id,
                accepted_by_name=_actor_name(
                    db,
                    cash_day.opening_accepted_by_user_id,
                ),
                accepted_at=cash_day.opening_accepted_at,
                bank_balance_after=(
                    initial_transaction.balance_after
                    if initial_transaction is not None
                    else None
                ),
            )
        )

    additional_allocations = (
        db.query(BranchCashDayAdditionalOpening)
        .filter(BranchCashDayAdditionalOpening.cash_day_id == cash_day.id)
        .order_by(
            BranchCashDayAdditionalOpening.submitted_at,
            BranchCashDayAdditionalOpening.id,
        )
        .all()
    )
    additional_transactions = (
        db.query(BranchBankTransaction)
        .filter(
            BranchBankTransaction.source_type == "cash_day_additional_opening",
            BranchBankTransaction.source_id.in_(
                [allocation.id for allocation in additional_allocations]
            ),
        )
        .all()
        if additional_allocations
        else []
    )
    transaction_by_allocation_id = {
        transaction.source_id: transaction
        for transaction in additional_transactions
    }
    allocations.extend(
        BranchCashDayOpeningAllocationOut(
            allocation_type="additional",
            allocation_id=allocation.id,
            amount=allocation.amount,
            status=allocation.status,
            submitted_by_user_id=allocation.submitted_by_user_id,
            submitted_by_name=_actor_name(db, allocation.submitted_by_user_id),
            submitted_at=allocation.submitted_at,
            accepted_by_user_id=(
                allocation.reviewed_by_user_id
                if allocation.status == "accepted"
                else None
            ),
            accepted_by_name=(
                _actor_name(db, allocation.reviewed_by_user_id)
                if allocation.status == "accepted"
                else None
            ),
            accepted_at=(
                allocation.reviewed_at
                if allocation.status == "accepted"
                else None
            ),
            note=allocation.note,
            bank_balance_after=(
                transaction_by_allocation_id[allocation.id].balance_after
                if allocation.id in transaction_by_allocation_id
                else None
            ),
        )
        for allocation in additional_allocations
    )
    return allocations


def _additional_opening_out(
    db: Session,
    allocation: BranchCashDayAdditionalOpening,
) -> BranchCashDayAdditionalOpeningOut:
    cash_day = db.get(BranchCashDay, allocation.cash_day_id)
    if cash_day is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Additional cash allocation references a missing cash day",
        )
    bank_transaction = (
        db.query(BranchBankTransaction)
        .filter(
            BranchBankTransaction.source_type == "cash_day_additional_opening",
            BranchBankTransaction.source_id == allocation.id,
        )
        .first()
    )
    return BranchCashDayAdditionalOpeningOut(
        id=allocation.id,
        cash_day_id=cash_day.id,
        business_date=cash_day.business_date,
        amount=allocation.amount,
        status=allocation.status,
        submitted_by_user_id=allocation.submitted_by_user_id,
        submitted_by_name=_actor_name(db, allocation.submitted_by_user_id) or "",
        submitted_at=allocation.submitted_at,
        reviewed_by_user_id=allocation.reviewed_by_user_id,
        reviewed_by_name=_actor_name(db, allocation.reviewed_by_user_id),
        reviewed_at=allocation.reviewed_at,
        note=allocation.note,
        review_note=allocation.review_note,
        bank_balance_after=(
            bank_transaction.balance_after if bank_transaction is not None else None
        ),
    )


def _bank_transactions_for_cash_day(
    db: Session,
    cash_day: BranchCashDay,
) -> list[BranchBankTransactionOut]:
    rows = (
        db.query(BranchBankTransaction, User.full_name)
        .join(User, User.id == BranchBankTransaction.actor_user_id)
        .join(
            BranchBankAccount,
            BranchBankAccount.id == BranchBankTransaction.branch_bank_account_id,
        )
        .filter(
            BranchBankAccount.branch_office_id == cash_day.branch_office_id,
            or_(
                BranchBankTransaction.cash_day_id == cash_day.id,
                and_(
                    BranchBankTransaction.transaction_type == "super_admin_credit",
                    BranchBankTransaction.business_date == cash_day.business_date,
                ),
            ),
        )
        .order_by(BranchBankTransaction.created_at, BranchBankTransaction.id)
        .all()
    )
    return [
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
        for transaction, actor_name in rows
    ]


def _bank_balance_after_day(
    db: Session,
    branch_id: int,
    business_date: date,
) -> Decimal:
    transaction = (
        db.query(BranchBankTransaction)
        .join(
            BranchBankAccount,
            BranchBankAccount.id == BranchBankTransaction.branch_bank_account_id,
        )
        .filter(
            BranchBankAccount.branch_office_id == branch_id,
            BranchBankTransaction.business_date <= business_date,
        )
        .order_by(
            BranchBankTransaction.business_date.desc(),
            BranchBankTransaction.created_at.desc(),
            BranchBankTransaction.id.desc(),
        )
        .first()
    )
    return transaction.balance_after if transaction is not None else _MONEY_ZERO


def _cash_day_bank_movement(
    db: Session,
    cash_day: BranchCashDay,
    transaction_type: str,
) -> BranchBankTransaction | None:
    return (
        db.query(BranchBankTransaction)
        .filter(
            BranchBankTransaction.cash_day_id == cash_day.id,
            BranchBankTransaction.transaction_type == transaction_type,
        )
        .order_by(BranchBankTransaction.id.desc())
        .first()
    )


def _bank_balance_before_opening(
    db: Session,
    cash_day: BranchCashDay,
) -> Decimal:
    opening_movement = _cash_day_bank_movement(
        db,
        cash_day,
        "cash_day_opening",
    )
    if opening_movement is not None:
        if opening_movement.direction == "debit":
            return opening_movement.balance_after + opening_movement.amount
        return opening_movement.balance_after - opening_movement.amount

    before_opening_at = (
        cash_day.opening_accepted_at or cash_day.opening_submitted_at
    )
    transactions = db.query(BranchBankTransaction).join(
        BranchBankAccount,
        BranchBankAccount.id == BranchBankTransaction.branch_bank_account_id,
    ).filter(
        BranchBankAccount.branch_office_id == cash_day.branch_office_id,
    )
    if before_opening_at is None:
        transactions = transactions.filter(
            BranchBankTransaction.business_date < cash_day.business_date,
        )
    else:
        transactions = transactions.filter(
            or_(
                BranchBankTransaction.business_date < cash_day.business_date,
                and_(
                    BranchBankTransaction.business_date == cash_day.business_date,
                    BranchBankTransaction.created_at <= before_opening_at,
                ),
            ),
        )
    transaction = transactions.order_by(
        BranchBankTransaction.business_date.desc(),
        BranchBankTransaction.created_at.desc(),
        BranchBankTransaction.id.desc(),
    ).first()
    return transaction.balance_after if transaction is not None else _MONEY_ZERO


def _bank_balance_after_cash_day_stage(
    db: Session,
    cash_day: BranchCashDay,
    transaction_type: str,
) -> Decimal | None:
    transaction = _cash_day_bank_movement(db, cash_day, transaction_type)
    return transaction.balance_after if transaction is not None else None


def _bank_balance_after_openings(
    db: Session,
    cash_day: BranchCashDay,
) -> Decimal | None:
    transaction = (
        db.query(BranchBankTransaction)
        .filter(
            BranchBankTransaction.cash_day_id == cash_day.id,
            BranchBankTransaction.transaction_type.in_(
                ("cash_day_opening", "cash_day_additional_opening")
            ),
        )
        .order_by(BranchBankTransaction.id.desc())
        .first()
    )
    return transaction.balance_after if transaction is not None else None


def _transaction_type_summaries(
    transactions: list[BranchCashTransaction],
) -> tuple[
    list[BranchCashTransactionTypeSummaryOut],
    int,
    int,
    Decimal,
    int,
    Decimal,
]:
    transaction_types = (
        "member_registration_payment",
        "share_purchase_payment",
        "savings_opening_payment",
        "investment_enrollment_payment",
        "investment_payment",
        "fixed_deposit_payment",
        "deposit",
        "withdrawal",
    )
    totals = {
        transaction_type: [0, _MONEY_ZERO]
        for transaction_type in transaction_types
    }
    for transaction in transactions:
        if transaction.status != "verified":
            continue
        totals[transaction.transaction_type][0] += 1
        totals[transaction.transaction_type][1] += transaction.amount

    summaries = [
        BranchCashTransactionTypeSummaryOut(
            transaction_type=transaction_type,
            transaction_count=count,
            total_amount=amount,
        )
        for transaction_type, (count, amount) in totals.items()
    ]
    received_count = sum(
        count
        for transaction_type, (count, _) in totals.items()
        if transaction_type != "withdrawal"
    )
    received_amount = sum(
        (
            amount
            for transaction_type, (_, amount) in totals.items()
            if transaction_type != "withdrawal"
        ),
        _MONEY_ZERO,
    )
    withdrawal_count, withdrawal_amount = totals["withdrawal"]
    return (
        summaries,
        sum(count for count, _ in totals.values()),
        received_count,
        received_amount,
        withdrawal_count,
        withdrawal_amount,
    )


def _transaction_out(
    db: Session,
    transaction: BranchCashTransaction,
) -> BranchCashTransactionOut:
    application_code = None
    fixed_deposit_application_code = None
    registration_application_code = None
    savings_application_code = None
    share_number = None
    account_number = None
    scheme_code = None
    scheme_name = None
    if transaction.transaction_type in {
        "investment_payment",
        "investment_enrollment_payment",
    }:
        enrollment = db.get(
            InvestmentEnrollment,
            transaction.investment_enrollment_id,
        )
        if not enrollment:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references a missing investment enrollment",
            )
        member = db.get(MemberApplication, enrollment.member_application_id)
        scheme = db.get(InvestmentScheme, enrollment.scheme_id)
        if not member or not member.member_code or not scheme:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references incomplete investment details",
            )
        application_code = enrollment.application_code
        scheme_code = scheme.code
        scheme_name = scheme.name
    elif transaction.transaction_type == "fixed_deposit_payment":
        application = db.get(
            FixedDepositAccountApplication,
            transaction.fixed_deposit_application_id,
        )
        if not application:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references a missing fixed-deposit application",
            )
        member = db.get(MemberApplication, application.member_application_id)
        scheme = db.get(DepositScheme, application.scheme_id)
        if not member or not member.member_code or not scheme:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Fixed-deposit cash transaction has incomplete member or scheme details",
            )
        fixed_deposit_application_code = application.application_code
        scheme_code = scheme.code
        scheme_name = scheme.name
    elif transaction.transaction_type in {"deposit", "withdrawal"}:
        account = db.get(SavingsAccount, transaction.savings_account_id)
        if not account:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references a missing Savings account",
            )
        member = db.get(MemberApplication, account.member_application_id)
        scheme = db.get(SavingsScheme, account.scheme_id)
        if not member or not member.member_code or not scheme:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references incomplete Savings account details",
            )
        account_number = account.account_number
        scheme_code = scheme.code
        scheme_name = scheme.name
    elif transaction.transaction_type == "member_registration_payment":
        member = db.get(MemberApplication, transaction.member_application_id)
        if not member:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references a missing member application",
            )
        registration_application_code = member.application_code
    elif transaction.transaction_type == "share_purchase_payment":
        share = db.get(Share, transaction.share_id)
        if not share:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references a missing share purchase",
            )
        member = db.get(MemberApplication, share.member_application_id)
        if not member:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Share purchase references a missing member application",
            )
        share_number = share.share_number
    else:
        application = db.get(
            SavingsAccountApplication,
            transaction.savings_application_id,
        )
        if not application:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Cash transaction references a missing Savings application",
            )
        member = db.get(MemberApplication, application.member_application_id)
        scheme = db.get(SavingsScheme, application.scheme_id)
        if not member or not scheme:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings application references incomplete member or scheme details",
            )
        savings_application_code = application.application_code
        scheme_code = scheme.code
        scheme_name = scheme.name
    return BranchCashTransactionOut(
        id=transaction.id,
        transaction_code=transaction.transaction_code,
        investment_application_code=application_code,
        fixed_deposit_application_code=fixed_deposit_application_code,
        member_registration_application_code=registration_application_code,
        share_number=share_number,
        savings_application_code=savings_application_code,
        savings_account_number=account_number,
        member_code=member.member_code,
        member_name=member.full_name,
        scheme_code=scheme_code,
        scheme_name=scheme_name,
        transaction_type=transaction.transaction_type,
        amount=transaction.amount,
        source_type=transaction.source_type,
        status=transaction.status,
        reference=transaction.reference,
        note=transaction.note,
        submitted_by_user_id=transaction.submitted_by_user_id,
        submitted_by_name=_actor_name(db, transaction.submitted_by_user_id) or "",
        submitted_at=transaction.submitted_at,
        reviewed_by_user_id=transaction.reviewed_by_user_id,
        reviewed_by_name=_actor_name(db, transaction.reviewed_by_user_id),
        reviewed_at=transaction.reviewed_at,
        balance_after=transaction.balance_after,
    )


def _bank_outflows_for_cash_day(
    db: Session,
    cash_day: BranchCashDay,
) -> list[BranchBankOutflowOut]:
    submitter = aliased(User)
    reviewer = aliased(User)
    rows = (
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
        .filter(
            BranchBankOutflow.branch_office_id == cash_day.branch_office_id,
            BranchBankOutflow.business_date == cash_day.business_date,
        )
        .order_by(BranchBankOutflow.submitted_at, BranchBankOutflow.id)
        .all()
    )
    return [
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
        for outflow, balance_after, submitted_by_name, reviewed_by_name in rows
    ]


def _day_out(db: Session, cash_day: BranchCashDay) -> BranchCashDayOut:
    branch = db.get(Office, cash_day.branch_office_id)
    if not branch:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Cash-day record references a missing branch",
        )
    transactions = _transactions(db, cash_day.id)
    (
        investment_collections,
        fixed_deposit_payments,
        savings_deposits,
        savings_withdrawals,
        member_registration_payments,
        share_purchase_payments,
    ) = _verified_totals(db, cash_day.id)
    (
        transaction_summaries,
        total_verified_transactions,
        total_cash_received_count,
        total_cash_received_amount,
        total_cash_withdrawal_count,
        total_cash_withdrawal_amount,
    ) = _transaction_type_summaries(transactions)
    total_accepted_opening_cash = _accepted_opening_total(db, cash_day)
    initial_opening_accepted = cash_day.opening_accepted_at is not None
    expected_closing = (
        total_accepted_opening_cash
        + investment_collections
        + fixed_deposit_payments
        + savings_deposits
        + member_registration_payments
        + share_purchase_payments
        - savings_withdrawals
        if initial_opening_accepted
        and cash_day.status != "holiday"
        else None
    )
    cash_available = (
        _MONEY_ZERO
        if cash_day.status in {"approved", "holiday"} or not initial_opening_accepted
        else expected_closing or _MONEY_ZERO
    )
    if cash_day.status == "open" and cash_day.closing_submitted_at is not None:
        accountant_approval_status = "returned_for_correction"
    else:
        accountant_approval_status = {
            "holiday": "not_applicable",
            "awaiting_accountant": "pending",
            "approved": "approved",
        }.get(cash_day.status, "not_submitted")
    return BranchCashDayOut(
        id=cash_day.id,
        branch_code=branch.code,
        branch_name=branch.name,
        business_date=cash_day.business_date,
        status=cash_day.status,
        accountant_approval_status=accountant_approval_status,
        opening_amount=cash_day.opening_amount,
        opening_submitted_by_user_id=cash_day.opening_submitted_by_user_id,
        opening_submitted_at=cash_day.opening_submitted_at,
        opening_accepted_by_user_id=cash_day.opening_accepted_by_user_id,
        opening_accepted_at=cash_day.opening_accepted_at,
        opening_allocations=_opening_allocations_out(db, cash_day),
        total_accepted_opening_cash=total_accepted_opening_cash,
        cash_available_amount=cash_available,
        bank_balance_before_opening=_bank_balance_before_opening(db, cash_day),
        bank_balance_after_opening=_bank_balance_after_openings(db, cash_day),
        bank_balance_after_closing=_bank_balance_after_cash_day_stage(
            db,
            cash_day,
            "cash_day_closing_return",
        ),
        bank_balance_after_day=_bank_balance_after_day(
            db,
            cash_day.branch_office_id,
            cash_day.business_date,
        ),
        bank_transactions=_bank_transactions_for_cash_day(db, cash_day),
        bank_outflows=_bank_outflows_for_cash_day(db, cash_day),
        total_investment_collections=investment_collections,
        total_fixed_deposit_payments=fixed_deposit_payments,
        total_savings_deposits=savings_deposits,
        total_savings_withdrawals=savings_withdrawals,
        total_member_registration_payments=member_registration_payments,
        total_share_purchase_payments=share_purchase_payments,
        total_verified_transactions=total_verified_transactions,
        total_cash_received_count=total_cash_received_count,
        total_cash_received_amount=total_cash_received_amount,
        total_cash_withdrawal_count=total_cash_withdrawal_count,
        total_cash_withdrawal_amount=total_cash_withdrawal_amount,
        net_cash_movement=(
            total_cash_received_amount - total_cash_withdrawal_amount
        ),
        transactions_by_type=transaction_summaries,
        expected_closing_amount=expected_closing,
        closing_amount=cash_day.closing_amount,
        closing_difference=(
            cash_day.closing_amount - expected_closing
            if cash_day.closing_amount is not None and expected_closing is not None
            else None
        ),
        closing_submitted_by_user_id=cash_day.closing_submitted_by_user_id,
        closing_submitted_at=cash_day.closing_submitted_at,
        closing_approved_by_user_id=cash_day.closing_approved_by_user_id,
        closing_approved_at=cash_day.closing_approved_at,
        holiday_reason=cash_day.holiday_reason,
        transactions=[
            _transaction_out(db, transaction)
            for transaction in transactions
        ],
        fixed_deposit_savings_transfer_entries=transfer_entries_for_day(
            db,
            cash_day.branch_office_id,
            cash_day.business_date,
        ),
        created_at=cash_day.created_at,
    )


def _get_day(
    db: Session,
    cash_day_id: int,
    branch_id: int,
    *,
    for_update: bool = False,
) -> BranchCashDay:
    query = db.query(BranchCashDay).filter(
        BranchCashDay.id == cash_day_id,
        BranchCashDay.branch_office_id == branch_id,
    )
    if for_update:
        query = query.with_for_update()
    cash_day = query.first()
    if cash_day is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cash day not found")
    return cash_day
def _commit(db: Session, message: str) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cash-day operation conflicts with the current record state; refresh and retry",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception(message)
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            message,
        ) from exc


def _open_day_for_branch(
    db: Session,
    cash_day_id: int,
    branch_id: int,
    *,
    for_update: bool = False,
    require_today: bool = True,
) -> BranchCashDay:
    cash_day = _get_day(db, cash_day_id, branch_id, for_update=for_update)
    if cash_day.status != "open" or (
        require_today and cash_day.business_date != _business_today()
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Transactions are allowed only on an open cash day",
        )
    return cash_day
