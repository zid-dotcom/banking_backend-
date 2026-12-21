from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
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
    BranchCashDayReportOut,
    BranchCashDaySummaryOut,
    BranchCashSavingsTransactionCreate,
    CashierSavingsAccountLookupOut,
    BranchCashTransactionBulkCreate,
    BranchCashTransactionCreate,
    BranchCashTransactionDecision,
    BranchCashTransactionOut,
    CollectionAgentCurrentCashDayOut,
)
from app.schemas.branch_accountant_online_transaction_report import (
    BranchAccountantOnlineTransactionReportOut,
)
from app.schemas.branch_savings_withdrawal_limit import (
    BranchSavingsWithdrawalLimitOut,
    BranchSavingsWithdrawalLimitSet,
)
from app.services import (
    branch_accountant_online_transaction_service,
    branch_cash_day_report_service,
    branch_cash_day_service,
    branch_cash_day_summary_service,
    branch_cash_transaction_service,
    branch_savings_withdrawal_limit_service,
)

router = APIRouter()


@router.get(
    "/accountant/online-transactions/report",
    response_model=BranchAccountantOnlineTransactionReportOut,
    response_model_exclude_none=True,
    tags=["Branch Accountant Online Transaction Report APIs"],
    summary=(
        "Report online member, Savings, share, investment, and Fixed Deposit payments by date"
    ),
    description=(
        "Date filters apply to the transaction submission date in Asia/Kolkata. "
        "Set all_dates=true to include all history; detailed rows remain paginated "
        "and totals cover all matching records. "
        "Credited totals include payments whose latest Branch or District "
        "Accountant credit decision is credited. Branch Manager approval is "
        "reported separately and is not required for the credited totals."
    ),
)
async def get_branch_accountant_online_transaction_report(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    all_dates: Annotated[
        bool,
        Query(description="Include all history; cannot be combined with date filters."),
    ] = False,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await branch_accountant_online_transaction_service.get_online_transaction_report(
        db,
        accountant,
        limit,
        offset,
        from_date,
        to_date,
        all_dates=all_dates,
    )


@router.get(
    "/branch-manager/online-transactions/report",
    response_model=BranchAccountantOnlineTransactionReportOut,
    response_model_exclude_none=True,
    tags=["Branch Manager Online Transaction Report APIs"],
    summary=(
        "Report online member, Savings, share, investment, and Fixed Deposit payments by date"
    ),
    description=(
        "Date filters apply to the transaction submission date in Asia/Kolkata. "
        "Set all_dates=true to include all history; detailed rows remain paginated "
        "and totals cover all matching records. "
        "Credited totals include payments whose latest Branch or District "
        "Accountant credit decision is credited. Branch Manager approval is "
        "reported separately and is not required for the credited totals."
    ),
)
async def get_branch_manager_online_transaction_report(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    all_dates: Annotated[
        bool,
        Query(description="Include all history; cannot be combined with date filters."),
    ] = False,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await branch_accountant_online_transaction_service.get_online_transaction_report(
        db,
        manager,
        limit,
        offset,
        from_date,
        to_date,
        role_code="BRANCH_MANAGER",
        all_dates=all_dates,
    )


@router.get(
    "/branch-manager/savings/daily-withdrawal-limit",
    response_model=BranchSavingsWithdrawalLimitOut,
    tags=["Branch Manager Savings Withdrawal Limit APIs"],
    summary="Get the branch's daily per-member Savings withdrawal limit",
)
def get_branch_manager_daily_savings_withdrawal_limit(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return branch_savings_withdrawal_limit_service.get_manager_daily_withdrawal_limit(
        db,
        manager,
    )


@router.put(
    "/branch-manager/savings/daily-withdrawal-limit",
    response_model=BranchSavingsWithdrawalLimitOut,
    tags=["Branch Manager Savings Withdrawal Limit APIs"],
    summary="Set or update the branch's daily per-member Savings withdrawal limit",
)
def set_branch_manager_daily_savings_withdrawal_limit(
    data: BranchSavingsWithdrawalLimitSet,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return branch_savings_withdrawal_limit_service.set_manager_daily_withdrawal_limit(
        db,
        manager,
        data,
    )


@router.post(
    "/accountant/branch-cash-days/opening",
    response_model=BranchCashDayOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Branch Accountant Daily Cash APIs"],
    summary="Submit today's branch opening cash to the Cashier",
)
def submit_branch_opening_cash(
    data: BranchCashDayOpeningCreate,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_cash_day_service.submit_opening(db, accountant, data)


@router.patch(
    "/accountant/branch-cash-days/{cash_day_id}/opening",
    response_model=BranchCashDayOut,
    tags=["Branch Accountant Daily Cash APIs"],
    summary="Correct opening cash before Cashier acceptance",
)
def update_branch_opening_cash(
    cash_day_id: Annotated[int, Path(gt=0)],
    data: BranchCashDayOpeningUpdate,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_cash_day_service.update_opening(
        db,
        accountant,
        cash_day_id,
        data,
    )


@router.post(
    "/accountant/branch-cash-days/{cash_day_id}/additional-openings",
    response_model=BranchCashDayAdditionalOpeningOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Branch Accountant Daily Cash APIs"],
    summary="Assign additional cash to an already-open branch cash day",
    description=(
        "Creates a separately tracked same-day cash allocation. The bank is debited "
        "only after the Cashier accepts the allocation."
    ),
)
def submit_additional_branch_opening_cash(
    cash_day_id: Annotated[int, Path(gt=0)],
    data: BranchCashDayAdditionalOpeningCreate,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_cash_day_service.submit_additional_opening(
        db,
        accountant,
        cash_day_id,
        data,
    )


@router.post(
    "/accountant/branch-cash-days/holiday",
    response_model=BranchCashDayOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Branch Accountant Daily Cash APIs"],
    summary="Mark a branch business date as a holiday",
)
def mark_branch_cash_holiday(
    data: BranchCashDayHolidayCreate,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_cash_day_service.mark_holiday(db, accountant, data)


@router.get(
    "/accountant/branch-cash-days/pending-closing",
    response_model=list[BranchCashDayOut],
    tags=["Branch Accountant Daily Cash APIs"],
    summary="List branch cash days awaiting Accountant verification",
)
def list_branch_cash_days_pending_closing(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_cash_day_service.list_pending_closings(db, accountant)


@router.get(
    "/accountant/branch-cash-days/holidays",
    response_model=BranchCashDayListOut,
    tags=["Branch Accountant Daily Cash APIs"],
    summary="List branch holidays and their reasons for the Accountant",
)
def list_accountant_branch_holidays(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_cash_day_service.list_branch_holidays(
        db,
        accountant,
        "BRANCH_ACCOUNTANT",
        limit,
        offset,
        from_date,
        to_date,
    )


@router.get(
    "/accountant/branch-cash-days/today",
    response_model=BranchCashDayOut,
    tags=["Branch Accountant Daily Cash APIs"],
    summary="View today's opening cash and cash-day status",
)
def get_accountant_today_branch_cash_day(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_cash_day_service.get_accountant_today_day(db, accountant)


@router.get(
    "/accountant/branch-cash-days/summary",
    response_model=BranchCashDaySummaryOut,
    tags=["Branch Accountant Daily Cash APIs"],
    summary="Summarize today's cash and credited online receipts",
    description=(
        "Returns summary totals and paginated Super Admin credits and bank outflows. "
        "Outflow totals include approved workflows; pending requests are reported "
        "separately and do not affect the bank balance. "
        "With no date filters, summarizes today. Provide both from_date and to_date "
        "for a range, or set all_dates=true for all history."
    ),
)
async def get_accountant_branch_cash_day_summary(
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    all_dates: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await branch_cash_day_summary_service.get_branch_cash_day_summary(
        db,
        accountant,
        "BRANCH_ACCOUNTANT",
        from_date,
        to_date,
        all_dates,
        limit,
        offset,
    )


@router.get(
    "/accountant/branch-cash-days/report",
    response_model=BranchCashDayReportOut,
    tags=["Branch Accountant Daily Cash APIs"],
    summary="View branch cash days and receipt totals for a date range",
    description=(
        "Set all_dates=true to include all history. Cash days, bank movements, and "
        "bank outflows are paginated; approved outflow totals and pending request "
        "totals cover the full selected range."
    ),
)
def get_accountant_branch_cash_report(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    all_dates: Annotated[
        bool,
        Query(description="Include all history; cannot be combined with date filters."),
    ] = False,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_cash_day_report_service.get_cash_day_report(
        db,
        accountant,
        "BRANCH_ACCOUNTANT",
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


@router.get(
    "/accountant/branch-cash-days/{cash_day_id}",
    response_model=BranchCashDayOut,
    tags=["Branch Accountant Daily Cash APIs"],
    summary="View one cash day and its transactions",
)
def get_accountant_branch_cash_day(
    cash_day_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_cash_day_service.get_accountant_day(
        db,
        accountant,
        cash_day_id,
    )


@router.patch(
    "/accountant/branch-cash-days/{cash_day_id}/closing-decision",
    response_model=BranchCashDayOut,
    tags=["Branch Accountant Daily Cash APIs"],
    summary="Approve or return the Cashier's daily closing",
)
def decide_branch_cash_day_closing(
    cash_day_id: Annotated[int, Path(gt=0)],
    data: BranchCashDayClosingDecision,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return branch_cash_day_service.decide_closing(
        db,
        accountant,
        cash_day_id,
        data,
    )


@router.get(
    "/cashier/branch-cash-days/pending-opening",
    response_model=list[BranchCashDayOut],
    tags=["Cashier Daily Cash APIs"],
    summary="List today's opening cash awaiting Cashier acceptance",
)
def list_cashier_pending_branch_openings(
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_cash_day_service.list_pending_openings(db, cashier)


@router.get(
    "/cashier/branch-cash-days/additional-openings/pending",
    response_model=list[BranchCashDayAdditionalOpeningOut],
    tags=["Cashier Daily Cash APIs"],
    summary="List additional cash allocations awaiting Cashier acceptance",
)
def list_cashier_pending_additional_openings(
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_cash_day_service.list_pending_additional_openings(db, cashier)


@router.patch(
    "/cashier/branch-cash-days/{cash_day_id}/opening-decision",
    response_model=BranchCashDayOut,
    tags=["Cashier Daily Cash APIs"],
    summary="Accept or reject today's opening cash",
)
def decide_cashier_branch_opening(
    cash_day_id: Annotated[int, Path(gt=0)],
    data: BranchCashDayOpeningDecision,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_cash_day_service.decide_opening(
        db,
        cashier,
        cash_day_id,
        data,
    )


@router.patch(
    "/cashier/branch-cash-days/{cash_day_id}/additional-openings/{allocation_id}/decision",
    response_model=BranchCashDayAdditionalOpeningOut,
    tags=["Cashier Daily Cash APIs"],
    summary="Accept or reject an additional cash allocation",
)
def decide_cashier_additional_opening(
    cash_day_id: Annotated[int, Path(gt=0)],
    allocation_id: Annotated[int, Path(gt=0)],
    data: BranchCashDayAdditionalOpeningDecision,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_cash_day_service.decide_additional_opening(
        db,
        cashier,
        cash_day_id,
        allocation_id,
        data,
    )


@router.get(
    "/cashier/branch-cash-days/current",
    response_model=BranchCashDayOut,
    tags=["Cashier Daily Cash APIs"],
    summary="View today's branch cash register",
)
def get_cashier_current_branch_cash_day(
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_cash_day_service.get_cashier_current_day(db, cashier)


@router.get(
    "/cashier/branch-cash-days/report",
    response_model=BranchCashDayReportOut,
    tags=["Cashier Daily Cash APIs"],
    summary="View branch cash days and receipt totals for a date range",
    description=(
        "Set all_dates=true to include all history. Detailed cash days are paginated; "
        "summary totals cover the complete selected history."
    ),
)
def get_cashier_branch_cash_report(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    all_dates: Annotated[
        bool,
        Query(description="Include all history; cannot be combined with date filters."),
    ] = False,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_cash_day_report_service.get_cash_day_report(
        db,
        cashier,
        "CASHIER",
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


@router.get(
    "/cashier/branch-cash-days/holidays",
    response_model=BranchCashDayListOut,
    tags=["Cashier Daily Cash APIs"],
    summary="List branch holidays and their reasons for the Cashier",
)
def list_cashier_branch_holidays(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_cash_day_service.list_branch_holidays(
        db,
        cashier,
        "CASHIER",
        limit,
        offset,
        from_date,
        to_date,
    )


@router.get(
    "/cashier/savings-accounts/{account_number}/lookup",
    response_model=CashierSavingsAccountLookupOut,
    tags=["Cashier Daily Cash APIs"],
    summary="Look up a Savings account and member before recording a transaction",
)
async def lookup_cashier_savings_account(
    account_number: Annotated[str, Path(min_length=1, max_length=16)],
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return await branch_cash_transaction_service.lookup_cashier_savings_account(
        db,
        cashier,
        account_number,
    )


@router.post(
    "/cashier/branch-cash-days/{cash_day_id}/transactions",
    response_model=BranchCashTransactionOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Cashier Daily Cash APIs"],
    summary="Record and post a Cashier investment collection",
)
def submit_cashier_branch_transaction(
    cash_day_id: Annotated[int, Path(gt=0)],
    data: BranchCashTransactionCreate,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_cash_transaction_service.submit_cashier_transaction(
        db,
        cashier,
        cash_day_id,
        data,
    )


@router.post(
    "/cashier/branch-cash-days/{cash_day_id}/savings-transactions",
    response_model=BranchCashTransactionOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Cashier Daily Cash APIs"],
    summary="Record a member's Savings deposit or withdrawal",
)
def submit_cashier_branch_savings_transaction(
    cash_day_id: Annotated[int, Path(gt=0)],
    data: BranchCashSavingsTransactionCreate,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_cash_transaction_service.submit_cashier_savings_transaction(
        db,
        cashier,
        cash_day_id,
        data,
    )


@router.get(
    "/cashier/branch-cash-days/{cash_day_id}/transactions/pending",
    response_model=list[BranchCashTransactionOut],
    tags=["Cashier Daily Cash APIs"],
    summary="List agent investment collections awaiting Cashier review",
)
def list_pending_collection_transactions(
    cash_day_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_cash_transaction_service.list_pending_transactions(
        db,
        cashier,
        cash_day_id,
    )


@router.patch(
    "/cashier/branch-cash-days/{cash_day_id}/transactions/{transaction_id}",
    response_model=BranchCashTransactionOut,
    tags=["Cashier Daily Cash APIs"],
    summary="Verify or reject one agent investment collection",
)
def decide_collection_transaction(
    cash_day_id: Annotated[int, Path(gt=0)],
    transaction_id: Annotated[int, Path(gt=0)],
    data: BranchCashTransactionDecision,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_cash_transaction_service.decide_agent_transaction(
        db,
        cashier,
        cash_day_id,
        transaction_id,
        data,
    )


@router.post(
    "/cashier/branch-cash-days/{cash_day_id}/closing",
    response_model=BranchCashDayOut,
    tags=["Cashier Daily Cash APIs"],
    summary="Submit actual end-of-day cash for Accountant verification",
)
def submit_cashier_branch_closing(
    cash_day_id: Annotated[int, Path(gt=0)],
    data: BranchCashDayClosingCreate,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return branch_cash_day_service.submit_closing(
        db,
        cashier,
        cash_day_id,
        data,
    )


@router.post(
    "/collection-agent/branch-cash-days/{cash_day_id}/transactions/bulk",
    response_model=list[BranchCashTransactionOut],
    status_code=status.HTTP_201_CREATED,
    tags=["Collection Agent Daily Cash APIs"],
    summary="Submit a batch of investment collections for Cashier review",
)
def submit_collection_agent_transactions(
    cash_day_id: Annotated[int, Path(gt=0)],
    data: BranchCashTransactionBulkCreate,
    db: Session = Depends(get_db),
    agent: User = Depends(require_roles("COLLECTION_AGENT")),
):
    return branch_cash_transaction_service.submit_agent_bulk_transactions(
        db,
        agent,
        cash_day_id,
        data,
    )


@router.get(
    "/collection-agent/branch-cash-days/current",
    response_model=CollectionAgentCurrentCashDayOut,
    tags=["Collection Agent Daily Cash APIs"],
    summary="Get today's cash day ID for collection submissions",
)
def get_collection_agent_current_branch_cash_day(
    db: Session = Depends(get_db),
    agent: User = Depends(require_roles("COLLECTION_AGENT")),
):
    return branch_cash_day_service.get_collection_agent_current_day(db, agent)


@router.get(
    "/collection-agent/branch-cash-days/{cash_day_id}/transactions",
    response_model=list[BranchCashTransactionOut],
    tags=["Collection Agent Daily Cash APIs"],
    summary="View the agent's submitted investment collections for a cash day",
)
def list_collection_agent_transactions(
    cash_day_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    agent: User = Depends(require_roles("COLLECTION_AGENT")),
):
    return branch_cash_transaction_service.list_agent_transactions(
        db,
        agent,
        cash_day_id,
    )


@router.get(
    "/branch-manager/branch-cash-days",
    response_model=BranchCashDayListOut,
    tags=["Branch Manager Daily Cash APIs"],
    summary="List all non-holiday cash days in the manager's branch",
)
def list_manager_branch_cash_days(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return branch_cash_day_service.list_manager_cash_days(
        db,
        manager,
        limit,
        offset,
        from_date,
        to_date,
    )


@router.get(
    "/branch-manager/branch-cash-days/report",
    response_model=BranchCashDayReportOut,
    tags=["Branch Manager Daily Cash APIs"],
    summary="View all cash days and receipt totals for a date range",
    description=(
        "Set all_dates=true to include all history. Cash days, bank movements, and "
        "bank outflows are paginated; approved outflow totals and pending request "
        "totals cover the full selected range."
    ),
)
def get_manager_branch_cash_report(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    all_dates: Annotated[
        bool,
        Query(description="Include all history; cannot be combined with date filters."),
    ] = False,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return branch_cash_day_report_service.get_cash_day_report(
        db,
        manager,
        "BRANCH_MANAGER",
        limit,
        offset,
        from_date,
        to_date,
        all_dates,
    )


@router.get(
    "/branch-manager/branch-cash-days/summary",
    response_model=BranchCashDaySummaryOut,
    tags=["Branch Manager Daily Cash APIs"],
    summary="Summarize today's cash and credited online receipts",
    description=(
        "Returns summary totals and paginated Super Admin credits and bank outflows. "
        "Outflow totals include approved workflows; pending requests are reported "
        "separately and do not affect the bank balance. "
        "With no date filters, summarizes today. Provide both from_date and to_date "
        "for a range, or set all_dates=true for all history."
    ),
)
async def get_manager_branch_cash_day_summary(
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    all_dates: Annotated[bool, Query()] = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await branch_cash_day_summary_service.get_branch_cash_day_summary(
        db,
        manager,
        "BRANCH_MANAGER",
        from_date,
        to_date,
        all_dates,
        limit,
        offset,
    )


@router.get(
    "/branch-manager/branch-cash-days/holidays",
    response_model=BranchCashDayListOut,
    tags=["Branch Manager Daily Cash APIs"],
    summary="List branch holidays and their reasons for the Branch Manager",
)
def list_manager_branch_holidays(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    from_date: Annotated[date | None, Query()] = None,
    to_date: Annotated[date | None, Query()] = None,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return branch_cash_day_service.list_branch_holidays(
        db,
        manager,
        "BRANCH_MANAGER",
        limit,
        offset,
        from_date,
        to_date,
    )


@router.get(
    "/branch-manager/branch-cash-days/{cash_day_id}",
    response_model=BranchCashDayOut,
    tags=["Branch Manager Daily Cash APIs"],
    summary="View a cash day and full reconciliation",
)
def get_manager_branch_cash_day(
    cash_day_id: Annotated[int, Path(gt=0)],
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return branch_cash_day_service.get_manager_cash_day(
        db,
        manager,
        cash_day_id,
    )
