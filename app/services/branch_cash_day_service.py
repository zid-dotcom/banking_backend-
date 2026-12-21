from datetime import date, datetime

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.branch_bank_balance import BranchCashDayAdditionalOpening
from app.models.branch_cash_day import BranchCashDay, BranchCashTransaction
from app.models.user import User
from app.schemas.branch_cash_day import (
    BranchCashDayAdditionalOpeningCreate,
    BranchCashDayAdditionalOpeningDecision,
    BranchCashDayAdditionalOpeningOut,
    BranchCashDayClosingCreate,
    BranchCashDayClosingDecision,
    BranchCashDayHolidayCreate,
    BranchCashDayListOut,
    BranchCashDayOpeningCreate,
    BranchCashDayOpeningDecision,
    BranchCashDayOpeningUpdate,
    BranchCashDayOut,
    CollectionAgentCurrentCashDayOut,
)
from app.services.branch_cash_day_common import (
    _add_audit,
    _additional_opening_out,
    _branch_for_user,
    _business_today,
    _commit,
    _day_out,
    _get_day,
    _open_day_for_branch,
    _verified_totals,
)
from app.services.branch_cash_day_scheduler import ensure_upcoming_sunday_holidays
from app.services.cost_centre_service import lock_cost_centre_for_branch
from app.services.branch_bank_balance_service import record_bank_movement


def submit_opening(
    db: Session,
    accountant: User,
    data: BranchCashDayOpeningCreate,
) -> BranchCashDayOut:
    branch = _branch_for_user(db, accountant, "BRANCH_ACCOUNTANT")
    business_date = data.business_date or _business_today()
    if business_date != _business_today():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Opening cash can only be submitted for today's business date",
        )
    ensure_upcoming_sunday_holidays(db, business_date)
    if business_date.weekday() == 6:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Sunday is automatically marked as a holiday; opening cash cannot be submitted",
        )
    existing_day = (
        db.query(BranchCashDay)
        .filter(
            BranchCashDay.branch_office_id == branch.id,
            BranchCashDay.business_date == business_date,
        )
        .first()
    )
    if existing_day:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A cash-day record already exists for this branch and date",
        )
    unfinished_previous_day = (
        db.query(BranchCashDay)
        .filter(
            BranchCashDay.branch_office_id == branch.id,
            BranchCashDay.business_date < business_date,
            BranchCashDay.status.in_(
                ("awaiting_cashier", "open", "awaiting_accountant")
            ),
        )
        .first()
    )
    if unfinished_previous_day:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Complete the previous branch cash day before opening a new day",
        )
    try:
        lock_cost_centre_for_branch(db, branch.id)
    except HTTPException:
        db.rollback()
        raise

    cash_day = BranchCashDay(
        branch_office_id=branch.id,
        business_date=business_date,
        status="awaiting_cashier",
        opening_amount=data.opening_amount,
        opening_submitted_by_user_id=accountant.id,
        opening_submitted_at=datetime.utcnow(),
    )
    db.add(cash_day)
    try:
        db.flush()
        _add_audit(
            db,
            cash_day,
            accountant,
            "opening_submitted",
            f"Opening amount: {data.opening_amount}",
        )
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Opening cash was already submitted for this branch and date",
        ) from exc
    _commit(db, "Could not submit branch opening cash")
    return _day_out(db, cash_day)


def update_opening(
    db: Session,
    accountant: User,
    cash_day_id: int,
    data: BranchCashDayOpeningUpdate,
) -> BranchCashDayOut:
    branch = _branch_for_user(db, accountant, "BRANCH_ACCOUNTANT")
    cash_day = _get_day(db, cash_day_id, branch.id, for_update=True)
    if cash_day.status != "awaiting_cashier" or cash_day.opening_accepted_at:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Opening cash can only be corrected before cashier acceptance",
        )
    cash_day.opening_amount = data.opening_amount
    _add_audit(
        db,
        cash_day,
        accountant,
        "opening_updated",
        f"Updated opening amount: {data.opening_amount}",
    )
    _commit(db, "Could not update branch opening cash")
    return _day_out(db, cash_day)


def mark_holiday(
    db: Session,
    accountant: User,
    data: BranchCashDayHolidayCreate,
) -> BranchCashDayOut:
    branch = _branch_for_user(db, accountant, "BRANCH_ACCOUNTANT")
    if data.business_date < _business_today():
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "A past business date cannot be marked as a holiday",
        )
    existing_day = (
        db.query(BranchCashDay)
        .filter(
            BranchCashDay.branch_office_id == branch.id,
            BranchCashDay.business_date == data.business_date,
        )
        .first()
    )
    if existing_day:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A cash-day record already exists for this branch and date",
        )
    cash_day = BranchCashDay(
        branch_office_id=branch.id,
        business_date=data.business_date,
        status="holiday",
        holiday_reason=data.reason,
        holiday_marked_by_user_id=accountant.id,
        holiday_marked_at=datetime.utcnow(),
    )
    db.add(cash_day)
    try:
        db.flush()
        _add_audit(db, cash_day, accountant, "holiday_marked", data.reason)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "A cash-day record already exists for this branch and date",
        ) from exc
    _commit(db, "Could not mark branch holiday")
    return _day_out(db, cash_day)


def list_pending_openings(
    db: Session,
    cashier: User,
) -> list[BranchCashDayOut]:
    branch = _branch_for_user(db, cashier, "CASHIER")
    days = (
        db.query(BranchCashDay)
        .filter(
            BranchCashDay.branch_office_id == branch.id,
            BranchCashDay.status == "awaiting_cashier",
        )
        .order_by(BranchCashDay.business_date, BranchCashDay.id)
        .all()
    )
    return [_day_out(db, day) for day in days]


def decide_opening(
    db: Session,
    cashier: User,
    cash_day_id: int,
    data: BranchCashDayOpeningDecision,
) -> BranchCashDayOut:
    branch = _branch_for_user(db, cashier, "CASHIER")
    cash_day = _get_day(db, cash_day_id, branch.id, for_update=True)
    if cash_day.status != "awaiting_cashier":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cash day is not awaiting cashier opening confirmation",
        )
    if data.decision == "accepted":
        if cash_day.opening_amount is None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Cash day has no opening amount to accept",
            )
        record_bank_movement(
            db,
            branch,
            cash_day.opening_amount,
            "debit",
            "cash_day_opening",
            cashier,
            cash_day.business_date,
            "cash_day_opening",
            cash_day.id,
            cash_day.id,
            data.note,
        )
        cash_day.status = "open"
        cash_day.opening_accepted_by_user_id = cashier.id
        cash_day.opening_accepted_at = datetime.utcnow()
    _add_audit(
        db,
        cash_day,
        cashier,
        f"opening_{data.decision}",
        data.note,
    )
    _commit(db, "Could not save cashier opening decision")
    return _day_out(db, cash_day)


def submit_additional_opening(
    db: Session,
    accountant: User,
    cash_day_id: int,
    data: BranchCashDayAdditionalOpeningCreate,
) -> BranchCashDayAdditionalOpeningOut:
    branch = _branch_for_user(db, accountant, "BRANCH_ACCOUNTANT")
    cash_day = _get_day(db, cash_day_id, branch.id, for_update=True)
    if cash_day.status != "open" or cash_day.opening_accepted_at is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Additional cash can be assigned only to an open, cashier-accepted cash day",
        )
    allocation = BranchCashDayAdditionalOpening(
        cash_day_id=cash_day.id,
        amount=data.amount,
        status="awaiting_cashier",
        submitted_by_user_id=accountant.id,
        submitted_at=datetime.utcnow(),
        note=data.note,
    )
    db.add(allocation)
    db.flush()
    _add_audit(
        db,
        cash_day,
        accountant,
        "additional_opening_submitted",
        f"Additional cash allocation: {data.amount}"
        + (f". {data.note}" if data.note else ""),
    )
    _commit(db, "Could not submit additional branch cash")
    return _additional_opening_out(db, allocation)


def list_pending_additional_openings(
    db: Session,
    cashier: User,
) -> list[BranchCashDayAdditionalOpeningOut]:
    branch = _branch_for_user(db, cashier, "CASHIER")
    allocations = (
        db.query(BranchCashDayAdditionalOpening)
        .join(
            BranchCashDay,
            BranchCashDay.id == BranchCashDayAdditionalOpening.cash_day_id,
        )
        .filter(
            BranchCashDay.branch_office_id == branch.id,
            BranchCashDay.status == "open",
            BranchCashDayAdditionalOpening.status == "awaiting_cashier",
        )
        .order_by(
            BranchCashDay.business_date,
            BranchCashDayAdditionalOpening.submitted_at,
            BranchCashDayAdditionalOpening.id,
        )
        .all()
    )
    return [_additional_opening_out(db, allocation) for allocation in allocations]


def decide_additional_opening(
    db: Session,
    cashier: User,
    cash_day_id: int,
    allocation_id: int,
    data: BranchCashDayAdditionalOpeningDecision,
) -> BranchCashDayAdditionalOpeningOut:
    branch = _branch_for_user(db, cashier, "CASHIER")
    cash_day = _get_day(db, cash_day_id, branch.id, for_update=True)
    if cash_day.status != "open":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Additional cash can be accepted only while the cash day is open",
        )
    allocation = (
        db.query(BranchCashDayAdditionalOpening)
        .filter(
            BranchCashDayAdditionalOpening.id == allocation_id,
            BranchCashDayAdditionalOpening.cash_day_id == cash_day.id,
        )
        .with_for_update()
        .first()
    )
    if allocation is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Additional cash allocation not found",
        )
    if allocation.status != "awaiting_cashier":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Additional cash allocation has already been reviewed",
        )

    if data.decision == "accepted":
        record_bank_movement(
            db,
            branch,
            allocation.amount,
            "debit",
            "cash_day_additional_opening",
            cashier,
            cash_day.business_date,
            "cash_day_additional_opening",
            allocation.id,
            cash_day.id,
            data.note or allocation.note,
        )
        allocation.status = "accepted"
        event_type = "additional_opening_accepted"
    else:
        allocation.status = "rejected"
        event_type = "additional_opening_rejected"
    allocation.reviewed_by_user_id = cashier.id
    allocation.reviewed_at = datetime.utcnow()
    allocation.review_note = data.note
    _add_audit(
        db,
        cash_day,
        cashier,
        event_type,
        data.note or allocation.note,
    )
    _commit(db, "Could not save additional cash decision")
    return _additional_opening_out(db, allocation)


def get_cashier_current_day(db: Session, cashier: User) -> BranchCashDayOut:
    branch = _branch_for_user(db, cashier, "CASHIER")
    cash_day = (
        db.query(BranchCashDay)
        .filter(
            BranchCashDay.branch_office_id == branch.id,
            BranchCashDay.business_date == _business_today(),
        )
        .first()
    )
    if cash_day is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "No cash day has been opened")
    return _day_out(db, cash_day)


def get_collection_agent_current_day(
    db: Session,
    agent: User,
) -> CollectionAgentCurrentCashDayOut:
    branch = _branch_for_user(db, agent, "COLLECTION_AGENT")
    cash_day = (
        db.query(BranchCashDay)
        .filter(
            BranchCashDay.branch_office_id == branch.id,
            BranchCashDay.business_date == _business_today(),
        )
        .first()
    )
    if cash_day is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "No cash day has been opened for today",
        )
    return CollectionAgentCurrentCashDayOut(
        cash_day_id=cash_day.id,
        business_date=cash_day.business_date,
        status=cash_day.status,
    )


def submit_closing(
    db: Session,
    cashier: User,
    cash_day_id: int,
    data: BranchCashDayClosingCreate,
) -> BranchCashDayOut:
    branch = _branch_for_user(db, cashier, "CASHIER")
    cash_day = _open_day_for_branch(
        db,
        cash_day_id,
        branch.id,
        for_update=True,
        require_today=False,
    )
    pending_count = (
        db.query(BranchCashTransaction.id)
        .filter(
            BranchCashTransaction.cash_day_id == cash_day.id,
            BranchCashTransaction.status == "pending_cashier",
        )
        .count()
    )
    if pending_count:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Review all pending collection transactions before closing the day",
        )
    cash_day.closing_amount = data.closing_amount
    cash_day.closing_submitted_by_user_id = cashier.id
    cash_day.closing_submitted_at = datetime.utcnow()
    cash_day.closing_approved_by_user_id = None
    cash_day.closing_approved_at = None
    cash_day.status = "awaiting_accountant"
    _add_audit(
        db,
        cash_day,
        cashier,
        "closing_submitted",
        f"Closing amount: {data.closing_amount}"
        + (f". {data.note.strip()}" if data.note and data.note.strip() else ""),
    )
    _commit(db, "Could not submit branch closing cash")
    return _day_out(db, cash_day)


def list_pending_closings(
    db: Session,
    accountant: User,
) -> list[BranchCashDayOut]:
    branch = _branch_for_user(db, accountant, "BRANCH_ACCOUNTANT")
    days = (
        db.query(BranchCashDay)
        .filter(
            BranchCashDay.branch_office_id == branch.id,
            BranchCashDay.status == "awaiting_accountant",
        )
        .order_by(BranchCashDay.business_date.desc())
        .all()
    )
    return [_day_out(db, day) for day in days]


def decide_closing(
    db: Session,
    accountant: User,
    cash_day_id: int,
    data: BranchCashDayClosingDecision,
) -> BranchCashDayOut:
    branch = _branch_for_user(db, accountant, "BRANCH_ACCOUNTANT")
    cash_day = _get_day(db, cash_day_id, branch.id, for_update=True)
    if cash_day.status != "awaiting_accountant":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Cash day is not awaiting Accountant verification",
        )
    if data.decision == "needs_correction":
        cash_day.status = "open"
        cash_day.closing_approved_by_user_id = None
        cash_day.closing_approved_at = None
        event_type = "closing_returned"
        audit_note = f"Correction required: {data.note.strip()}"
    else:
        if cash_day.opening_amount is None or cash_day.opening_accepted_at is None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Cash day has no accepted opening amount to reconcile",
            )
        (
            investment,
            fixed_deposit_payments,
            deposits,
            withdrawals,
            registration_payments,
            share_payments,
        ) = _verified_totals(db, cash_day.id)
        accepted_opening_total = sum(
            (
                allocation.amount
                for allocation in db.query(BranchCashDayAdditionalOpening)
                .filter(
                    BranchCashDayAdditionalOpening.cash_day_id == cash_day.id,
                    BranchCashDayAdditionalOpening.status == "accepted",
                )
                .all()
            ),
            cash_day.opening_amount,
        )
        expected_amount = (
            accepted_opening_total
            + investment
            + fixed_deposit_payments
            + deposits
            + registration_payments
            + share_payments
            - withdrawals
        )
        if cash_day.closing_amount != expected_amount:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Closing cash does not match opening cash plus verified receipts, "
                "including Fixed Deposit receipts, and Savings deposits minus withdrawals",
            )
        record_bank_movement(
            db,
            branch,
            cash_day.closing_amount,
            "credit",
            "cash_day_closing_return",
            accountant,
            cash_day.business_date,
            "cash_day_closing",
            cash_day.id,
            cash_day.id,
            data.note,
        )
        cash_day.status = "approved"
        cash_day.closing_approved_by_user_id = accountant.id
        cash_day.closing_approved_at = datetime.utcnow()
        event_type = "closing_approved"
        audit_note = data.note
    _add_audit(db, cash_day, accountant, event_type, audit_note)
    _commit(db, "Could not save Accountant cash-day decision")
    return _day_out(db, cash_day)


def get_accountant_day(
    db: Session,
    accountant: User,
    cash_day_id: int,
) -> BranchCashDayOut:
    branch = _branch_for_user(db, accountant, "BRANCH_ACCOUNTANT")
    return _day_out(db, _get_day(db, cash_day_id, branch.id))


def get_accountant_today_day(
    db: Session,
    accountant: User,
) -> BranchCashDayOut:
    branch = _branch_for_user(db, accountant, "BRANCH_ACCOUNTANT")
    cash_day = (
        db.query(BranchCashDay)
        .filter(
            BranchCashDay.branch_office_id == branch.id,
            BranchCashDay.business_date == _business_today(),
        )
        .first()
    )
    if cash_day is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "No cash-day record has been created for today",
        )
    return _day_out(db, cash_day)


def list_manager_cash_days(
    db: Session,
    manager: User,
    limit: int,
    offset: int,
    from_date: date | None,
    to_date: date | None,
) -> BranchCashDayListOut:
    branch = _branch_for_user(db, manager, "BRANCH_MANAGER")
    if from_date and to_date and from_date > to_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "from_date must not be after to_date",
        )
    query = db.query(BranchCashDay).filter(
        BranchCashDay.branch_office_id == branch.id,
        BranchCashDay.status != "holiday",
    )
    if from_date:
        query = query.filter(BranchCashDay.business_date >= from_date)
    if to_date:
        query = query.filter(BranchCashDay.business_date <= to_date)
    total = query.count()
    days = (
        query.order_by(BranchCashDay.business_date.desc(), BranchCashDay.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return BranchCashDayListOut(
        items=[_day_out(db, cash_day) for cash_day in days],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_manager_cash_day(
    db: Session,
    manager: User,
    cash_day_id: int,
) -> BranchCashDayOut:
    branch = _branch_for_user(db, manager, "BRANCH_MANAGER")
    return _day_out(db, _get_day(db, cash_day_id, branch.id))


def list_branch_holidays(
    db: Session,
    staff: User,
    role_code: str,
    limit: int,
    offset: int,
    from_date: date | None,
    to_date: date | None,
) -> BranchCashDayListOut:
    branch = _branch_for_user(db, staff, role_code)
    if from_date and to_date and from_date > to_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "from_date must not be after to_date",
        )
    query = db.query(BranchCashDay).filter(
        BranchCashDay.branch_office_id == branch.id,
        BranchCashDay.status == "holiday",
    )
    if from_date:
        query = query.filter(BranchCashDay.business_date >= from_date)
    if to_date:
        query = query.filter(BranchCashDay.business_date <= to_date)
    total = query.count()
    days = (
        query.order_by(BranchCashDay.business_date.desc(), BranchCashDay.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    return BranchCashDayListOut(
        items=[_day_out(db, cash_day) for cash_day in days],
        total=total,
        limit=limit,
        offset=offset,
    )
