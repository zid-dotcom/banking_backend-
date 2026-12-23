from datetime import datetime
from decimal import Decimal
from uuid import uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.account_application import FixedDepositAccountApplication
from app.models.deposit_scheme import DepositScheme
from app.models.fixed_deposit_account import FixedDepositAccount
from app.models.fixed_deposit_savings_transfer import FixedDepositSavingsTransfer
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.savings_account import SavingsAccount
from app.models.savings_scheme import SavingsScheme
from app.models.user import User
from app.schemas.fixed_deposit_savings_transfer import (
    FixedDepositSavingsTransferCheckOut,
    FixedDepositSavingsTransferEntryOut,
)

_BUSINESS_TIMEZONE = ZoneInfo("Asia/Kolkata")


def _source_account(
    db: Session,
    application: FixedDepositAccountApplication,
    *,
    for_update: bool,
) -> SavingsAccount:
    if application.source_savings_account_id is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "FD application has no source Savings account",
        )
    query = db.query(SavingsAccount).filter(
        SavingsAccount.id == application.source_savings_account_id,
        SavingsAccount.member_application_id == application.member_application_id,
        SavingsAccount.branch_office_id == application.branch_office_id,
    )
    if for_update:
        query = query.with_for_update()
    account = query.first()
    if account is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Source Savings account no longer belongs to this member and branch",
        )
    return account


def _check_funds(
    db: Session,
    application: FixedDepositAccountApplication,
    account: SavingsAccount,
) -> tuple[SavingsScheme, Decimal]:
    scheme = db.get(SavingsScheme, account.scheme_id)
    if scheme is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Source Savings account references a missing scheme",
        )
    minimum_balance = Decimal(scheme.minimum_maintained_balance or 0)
    available = Decimal(account.balance) - minimum_balance
    if available < application.deposit_amount:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Insufficient available Savings balance for this FD transfer. "
            f"Available after minimum balance: {max(available, Decimal('0.00')):.2f}; "
            f"required: {application.deposit_amount:.2f}",
        )
    return scheme, minimum_balance


def check_application_source_funds(
    db: Session,
    application: FixedDepositAccountApplication,
    *,
    for_update: bool = False,
) -> tuple[SavingsAccount, SavingsScheme]:
    account = _source_account(db, application, for_update=for_update)
    scheme, _ = _check_funds(db, application, account)
    return account, scheme


def source_account_for_submission(
    db: Session,
    account_number: str,
    member: MemberApplication,
    branch: Office,
) -> tuple[SavingsAccount, SavingsScheme]:
    account = (
        db.query(SavingsAccount)
        .filter(
            SavingsAccount.account_number == account_number,
            SavingsAccount.member_application_id == member.id,
            SavingsAccount.branch_office_id == branch.id,
        )
        .first()
    )
    if account is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Source Savings account was not found for this member in your branch",
        )
    scheme = db.get(SavingsScheme, account.scheme_id)
    if scheme is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Source Savings account references a missing scheme",
        )
    return account, scheme


def cashier_savings_transfer_check(
    db: Session,
    application: FixedDepositAccountApplication,
) -> FixedDepositSavingsTransferCheckOut:
    account, scheme = check_application_source_funds(
        db,
        application,
        for_update=True,
    )
    member = db.get(MemberApplication, account.member_application_id)
    if member is None or not member.member_code:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Savings account references incomplete member details",
        )
    return FixedDepositSavingsTransferCheckOut(
        savings_account_number=account.account_number,
        member_code=member.member_code,
        member_name=member.full_name,
        current_balance=account.balance,
        minimum_maintained_balance=scheme.minimum_maintained_balance,
        fd_amount=application.deposit_amount,
        sufficient_balance=True,
    )


def post_savings_to_fd_transfer(
    db: Session,
    application: FixedDepositAccountApplication,
    fd_account: FixedDepositAccount,
    manager: User,
) -> FixedDepositSavingsTransfer:
    savings_account, _ = check_application_source_funds(
        db,
        application,
        for_update=True,
    )
    savings_account.balance -= application.deposit_amount
    transfer = FixedDepositSavingsTransfer(
        application_id=application.id,
        savings_account_id=savings_account.id,
        fixed_deposit_account_id=fd_account.id,
        member_application_id=application.member_application_id,
        branch_office_id=application.branch_office_id,
        amount=application.deposit_amount,
        savings_balance_after=savings_account.balance,
        approved_by_user_id=manager.id,
        business_date=datetime.now(_BUSINESS_TIMEZONE).date(),
        occurred_at=datetime.utcnow(),
        transfer_code=f"FDT-{uuid4().hex[:24].upper()}",
    )
    db.add(transfer)
    return transfer


def list_transfer_entries(
    db: Session,
    branch_id: int,
    from_date,
    to_date,
    limit: int,
    offset: int,
) -> tuple[int, list[FixedDepositSavingsTransferEntryOut]]:
    query = db.query(FixedDepositSavingsTransfer).filter(
        FixedDepositSavingsTransfer.branch_office_id == branch_id,
    )
    if from_date is not None:
        query = query.filter(FixedDepositSavingsTransfer.business_date >= from_date)
    if to_date is not None:
        query = query.filter(FixedDepositSavingsTransfer.business_date <= to_date)
    total = query.count()
    transfers = (
        query.order_by(
            FixedDepositSavingsTransfer.business_date.desc(),
            FixedDepositSavingsTransfer.occurred_at.desc(),
            FixedDepositSavingsTransfer.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    entries = []
    for transfer in transfers:
        application = db.get(
            FixedDepositAccountApplication,
            transfer.application_id,
        )
        savings = db.get(SavingsAccount, transfer.savings_account_id)
        fd_account = db.get(
            FixedDepositAccount,
            transfer.fixed_deposit_account_id,
        )
        member = db.get(MemberApplication, transfer.member_application_id)
        actor = db.get(User, transfer.approved_by_user_id)
        fd_scheme = db.get(DepositScheme, fd_account.scheme_id) if fd_account else None
        if (
            not application
            or not savings
            or not fd_account
            or not member
            or not member.member_code
            or not actor
            or not fd_scheme
        ):
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings-to-FD transfer has incomplete related records",
            )
        common = {
            "transfer_id": transfer.id,
            "transfer_code": transfer.transfer_code,
            "application_code": application.application_code,
            "member_code": member.member_code,
            "member_name": member.full_name,
            "savings_account_number": savings.account_number,
            "fixed_deposit_account_number": fd_account.account_number,
            "fixed_deposit_scheme_code": fd_scheme.code,
            "fixed_deposit_scheme_name": fd_scheme.name,
            "amount": transfer.amount,
            "business_date": transfer.business_date,
            "occurred_at": transfer.occurred_at,
            "approved_by_user_id": actor.id,
            "approved_by_name": actor.full_name,
        }
        entries.extend(
            (
                FixedDepositSavingsTransferEntryOut(
                    **common,
                    entry_type="savings_debit",
                    balance_after=transfer.savings_balance_after,
                ),
                FixedDepositSavingsTransferEntryOut(
                    **common,
                    entry_type="fixed_deposit_credit",
                    balance_after=fd_account.principal_amount,
                ),
            )
        )
    return total, entries


def transfer_totals(
    db: Session,
    branch_id: int,
    from_date,
    to_date,
) -> tuple[int, Decimal]:
    query = db.query(FixedDepositSavingsTransfer).filter(
        FixedDepositSavingsTransfer.branch_office_id == branch_id,
    )
    if from_date is not None:
        query = query.filter(FixedDepositSavingsTransfer.business_date >= from_date)
    if to_date is not None:
        query = query.filter(FixedDepositSavingsTransfer.business_date <= to_date)
    count, amount = query.with_entities(
        func.count(FixedDepositSavingsTransfer.id),
        func.coalesce(func.sum(FixedDepositSavingsTransfer.amount), 0),
    ).one()
    return count, Decimal(amount)


def transfer_entries_for_day(
    db: Session,
    branch_id: int,
    business_date,
) -> list[FixedDepositSavingsTransferEntryOut]:
    query = db.query(FixedDepositSavingsTransfer).filter(
        FixedDepositSavingsTransfer.branch_office_id == branch_id,
        FixedDepositSavingsTransfer.business_date == business_date,
    )
    transfers = query.order_by(
        FixedDepositSavingsTransfer.occurred_at,
        FixedDepositSavingsTransfer.id,
    ).all()
    entries = []
    for transfer in transfers:
        application = db.get(
            FixedDepositAccountApplication,
            transfer.application_id,
        )
        savings = db.get(SavingsAccount, transfer.savings_account_id)
        fd_account = db.get(
            FixedDepositAccount,
            transfer.fixed_deposit_account_id,
        )
        member = db.get(MemberApplication, transfer.member_application_id)
        actor = db.get(User, transfer.approved_by_user_id)
        fd_scheme = db.get(DepositScheme, fd_account.scheme_id) if fd_account else None
        if (
            not application
            or not savings
            or not fd_account
            or not member
            or not member.member_code
            or not actor
            or not fd_scheme
        ):
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings-to-FD transfer has incomplete related records",
            )
        common = {
            "transfer_id": transfer.id,
            "transfer_code": transfer.transfer_code,
            "application_code": application.application_code,
            "member_code": member.member_code,
            "member_name": member.full_name,
            "savings_account_number": savings.account_number,
            "fixed_deposit_account_number": fd_account.account_number,
            "fixed_deposit_scheme_code": fd_scheme.code,
            "fixed_deposit_scheme_name": fd_scheme.name,
            "amount": transfer.amount,
            "business_date": transfer.business_date,
            "occurred_at": transfer.occurred_at,
            "approved_by_user_id": actor.id,
            "approved_by_name": actor.full_name,
        }
        entries.extend(
            (
                FixedDepositSavingsTransferEntryOut(
                    **common,
                    entry_type="savings_debit",
                    balance_after=transfer.savings_balance_after,
                ),
                FixedDepositSavingsTransferEntryOut(
                    **common,
                    entry_type="fixed_deposit_credit",
                    balance_after=fd_account.principal_amount,
                ),
            )
        )
    return entries
