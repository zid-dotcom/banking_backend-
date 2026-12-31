import asyncio
import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError
from app.core.database import SessionLocal
from app.routers import (
    approved_fixed_deposit_accounts,
    account_product_codes,
    account_applications,
    auth,
    branch_accountant_member_directory,
    branch_bank_balance,
    branch_manager_member_directory,
    branch_cash_day,
    cost_centres,
    district_accountant_member_directory,
    deposit_schemes,
    employees,
    fixed_deposit_cheque_workflow,
    investment_schemes,
    investment_enrollments,
    loan_schemes,
    member_auth,
    member_registration,
    member_registration_settings,
    offices,
    savings_schemes,
    savings_cash_workflow,
    staff_activity_history,
    dashboard,
    roles,
    staff_schemes,
    share_setting,
    shares, 
    shares_online_flow,
    staff_applications,
    super_admin_directory,
    superadmin_branch_reports,

)
from app.services.branch_cash_day_common import _business_today
from app.services.branch_cash_day_scheduler import ensure_upcoming_sunday_holidays

# Agriculture Module
from app.routers.agriculture import (
    farmers as agriculture_farmers,
    land_details as agriculture_land_details,
    crops as agriculture_crops,
    input_categories as agriculture_input_categories,
    agriculture_inputs,  
    cultivations,
    cultivation_inputs,
    cultivation_expenses,
    harvests,
    trade,
    agriculture_loan_schemes,
    agriculture_loan_applications,
    agriculture_loan_verifications,
    agriculture_loan_approvals
)
  
    




logger = logging.getLogger(__name__)


def _ensure_today_sunday_holidays() -> None:
    with SessionLocal() as db:
        ensure_upcoming_sunday_holidays(db, _business_today())


async def _sunday_holiday_worker() -> None:
    while True:
        try:
            await asyncio.to_thread(_ensure_today_sunday_holidays)
        except SQLAlchemyError:
            logger.exception("Could not automatically mark Sunday branch holidays")
        await asyncio.sleep(5 * 60)


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(_sunday_holiday_worker())
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


tags_metadata = [
    {"name": "Public APIs", "description": "No login needed."},
    {
        "name": "Member Authentication APIs",
        "description": (
            "Approved members activate their own login using a Branch Manager-issued "
            "one-time code, then sign in with their member code and password."
        ),
    },
    {"name": "All Logged-in Users", "description": "Any valid login."},
    {"name": "Super Admin Employee APIs", "description": "Create, list, edit, deactivate, and link employee records. SUPER_ADMIN only."},
    {"name": "Super Admin Office APIs", "description": "Create and manage offices. District and branch account-number codes are assigned automatically and are immutable. SUPER_ADMIN only."},
    {"name": "Super Admin Role APIs", "description": "Create and list roles. SUPER_ADMIN only."},
    {"name": "Finance Cost Centre APIs", "description": "Create and assign branch cost centres. FINANCE_HEAD and SUPER_ADMIN."},
    {"name": "Super Admin Loan Scheme APIs", "description": "Create, list, edit, activate/deactivate, and soft-delete loan schemes. SUPER_ADMIN only."},
    {"name": "Super Admin Investment Scheme APIs", "description": "Configure recurring daily, weekly, and monthly investment schemes. SUPER_ADMIN only."},
    {"name": "Super Admin Deposit Scheme APIs", "description": "Configure one-time fixed-deposit schemes. SUPER_ADMIN only."},
    {"name": "Super Admin Savings Scheme APIs", "description": "Configure flexible-deposit savings schemes. SUPER_ADMIN only."},
    {"name": "Super Admin Account Number Settings", "description": "Configure immutable product bank codes used in account numbers. SUPER_ADMIN only."},
    {"name": "Staff Scheme APIs", "description": "View savings, loan, fixed-deposit, and investment schemes. Any authenticated user."},
    {"name": "Staff Investment Enrollment APIs", "description": "Submit member enrollments into active investment schemes using cash."},
    {"name": "Cashier Investment Enrollment APIs", "description": "Record cash receipt for investment enrollments."},
    {"name": "Branch Accountant Investment Enrollment APIs", "description": "Verify cash for investment enrollments."},
    {"name": "Branch Manager Investment Enrollment APIs", "description": "Approve and activate investment enrollments."},
    {
        "name": "Branch Accountant Online Transaction Report APIs",
        "description": (
            "View online member-registration, Savings-opening, and share-purchase "
            "payments for a date range with credited totals and workflow decisions."
        ),
    },
    {
        "name": "Branch Manager Online Transaction Report APIs",
        "description": (
            "View online member-registration, Savings-opening, and share-purchase "
            "payments for a date range in the manager's branch."
        ),
    },
    {
        "name": "Branch Accountant Approved Member Directory APIs",
        "description": (
            "View approved members assigned to the accountant's branch, including "
            "Savings deposits and withdrawals, investment payment histories, and "
            "approved Fixed Deposit details."
        ),
    },
    {
        "name": "Branch Manager Approved Member Directory APIs",
        "description": (
            "View approved members in the manager's branch, including their "
            "Savings, share, investment, and Fixed Deposit details."
        ),
    },
    {
        "name": "District Accountant Approved Member Directory APIs",
        "description": (
            "View approved members for a selected branch in the district, including "
            "their Savings, share, investment, and Fixed Deposit details."
        ),
    },
    {
        "name": "Branch Accountant Daily Cash APIs",
        "description": (
            "Submit opening cash, mark holidays, review cash-day details, and reconcile "
            "Cashier closing submissions."
        ),
    },
    {
        "name": "Cashier Daily Cash APIs",
        "description": (
            "Accept branch opening cash, record Savings deposits and withdrawals, "
            "review investment collections, and submit end-of-day closing cash."
        ),
    },
    {
        "name": "Collection Agent Daily Cash APIs",
        "description": (
            "View approved investment enrollments, get today's cash-day ID, and submit "
            "or review the agent's daily investment collections."
        ),
    },
    {
        "name": "Branch Manager Daily Cash APIs",
        "description": (
            "View all non-holiday cash days, receipt totals, Accountant approval "
            "statuses, reconciliations, and marked holidays for the manager's branch."
        ),
    },
    {"name": "Staff Account Application APIs", "description": "Submit savings and fixed-deposit account applications. Requires an authenticated user assigned to the member's branch."},
    {"name": "Cashier Account Application APIs", "description": "Cash receipt queues and history of cash member-registration and Savings actions performed by the Cashier."},
    {"name": "Branch Accountant Account Application APIs", "description": "Cash and online Savings reviews, forwarding, and member-registration/Savings actions performed by the Branch Accountant."},
    {
        "name": "District Accountant Savings Account Application APIs",
        "description": (
            "Verify online Savings payments forwarded by Branch Accountants and view "
            "member-registration and Savings actions performed by this District Accountant, "
            "optionally filtered by branch."
        ),
    },
    {
        "name": "District Accountant Approved Application APIs",
        "description": (
            "View approved member registrations and Savings applications across the "
            "District Accountant's district, optionally filtered by branch."
        ),
    },
    {"name": "Branch Manager Account Application APIs", "description": "Final Savings decisions and history of member-registration/Savings actions performed by the Branch Manager."},
    {"name": "Super Admin Member Registration Settings", "description": "Configure membership fees and payment QR images. SUPER_ADMIN only."},
    {"name": "Member Registration - Shared Staff APIs"},
    {"name": "Approved Member Directory APIs"},
    {
        "name": "Super Admin Member Directory APIs",
        "description": (
            "Search approved members and view their details, approved Savings "
            "accounts, approved shares, and Fixed Deposit accounts with branch "
            "filters and pagination."
        ),
    },
    {"name": "Staff - Referral APIs"},
    {
        "name": "Staff - My Applications APIs",
        "description": (
            "View your own pending and approved member-registration, Savings, and share applications. "
            "Date filters use Asia/Kolkata: omit both dates to see today's applications, "
            "provide both from_date and to_date for an inclusive range, or set all_dates=true "
            "for all historical records. Results are paginated."
        ),
    },
    {
        "name": "Staff Activity History APIs",
        "description": (
            "View this staff member's submitted member registrations, Savings "
            "applications, and share purchases with totals by payment method. "
            "Date filters use Asia/Kolkata."
        ),
    },
    {"name": "Branch Accountant - Payment Review APIs"},
    {
        "name": "Branch Approved Shares APIs",
        "description": (
            "View approved share purchases and registration shares for the "
            "current branch, including share-count and value totals."
        ),
    },
    {"name": "District Accountant - Online Payment APIs"},
    {"name": "Cashier - Cash Receipt APIs"},
    {"name": "Branch Manager - Final Approval APIs"},
    {"name": "HR Head Employee APIs", "description": "Manage employee records and designations. HR_HEAD and SUPER_ADMIN."},
    {"name": "HR Head Office APIs", "description": "List active offices for HR workflows. HR_HEAD and SUPER_ADMIN."},
    {"name": "Central Dashboard APIs", "description": "CEO, GM, and SUPER_ADMIN read-only dashboard."},
    {"name": "Super Admin Share Settings APIs","description": "Configure one-share amount. SUPER_ADMIN only."},
    {"name": "Share APIs","description": "Submit, view, update, and delete share applications."},
    {"name": "Share Cash Workflow APIs","description": "Cashier receipt, Branch Accountant verification and forwarding, Branch Manager approval, and staff-owned share-purchase lists."},
    {"name": "Share Online Workflow APIs","description": "Branch Accountant and District Accountant verification and Branch Manager approval for online share purchases."},

    # Agriculture Module
    {
        "name": "Agriculture - Farmers",
        "description": "Farmer registration, approved member lookup, farmer search and management."
    },
    {
        "name": "Agriculture - Land Details",
        "description": "Agricultural land registration, land records, document details and verification."
    },
    {
        "name": "Agriculture - Crop Master",
        "description": "Manage crop codes, crop names, categories, duration and active status."
    },
    {
        "name": "Agriculture - Input Categories",
        "description": "Create and manage agriculture input categories."
    },
    {
        "name": "Agriculture - Input Master",
        "description": "Create and manage agriculture inputs."
    },
    {
        "name": "Agriculture - Cultivation Management",
        "description": (
            "Manage farmer cultivation registration, "
            "land-wise and crop-wise cultivation records, "
            "cultivation seasons, expected harvest dates, "
            "yield details, submission, approval, rejection "
            "and cultivation status management."
        )
    },
    {
        "name": "Agriculture - Cultivation Input Management",
        "description": (
            "Manage agriculture inputs used in cultivation, "
            "including seeds, fertilizers, pesticides and other "
            "materials, quantity, unit price, purchase details, "
            "total input costs, approval and rejection."
        )
    },
    {
        "name": "Agriculture - Cultivation Expense Management",
        "description": (
            "Manage cultivation expenses including labour, "
            "irrigation, machinery, transportation, electricity "
            "and other expenses, payment details, expense tracking, "
            "approval and rejection."
        )
    },
    {
        "name": "Agriculture - Harvest Management",
        "description": (
            "Manage agricultural harvest registration, "
            "cultivation-wise and farmer-wise harvest records, "
            "harvest quantity, marketable quantity, damaged and "
            "rejected quantity, crop quality grading, moisture "
            "percentage, storage details, harvest approval, "
            "rejection and harvest summary reports."
        )
    },
    {
        "name": "Agriculture - Sales and Procurement",
        "description": (
            "Supplier and buyer management, crop procurement from "
            "farmers, agriculture input procurement, stock management, "
            "crop sales, input sales, payment tracking and stock reports."
        ),
    },
    {
        "name": "Agriculture - Loan Schemes",
        "description": "Create, view, update, activate and deactivate agriculture loan schemes.",
    },
    {
    "name": "Agriculture - Loan Applications",
    "description": "Create, update, submit and manage agriculture loan applications.",
    },
    {
    "name": "Agriculture - Loan Verification",
    "description": "Review, verify and reject agriculture loan applications.",
    },
    {
    "name": "Agriculture - Loan Approval",
    "description": "Review verified agriculture loan applications and approve or reject loan requests.",
    },
]

app = FastAPI(title="AFX Society ERP", openapi_tags=tags_metadata, lifespan=lifespan)

cors_origins = [
    origin.strip()
    for origin in os.getenv(
        "ALLOWED_ORIGINS",
        "http://localhost:3000,http://localhost:5173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(member_auth.router)
app.include_router(branch_accountant_member_directory.router)
app.include_router(branch_bank_balance.router)
app.include_router(branch_manager_member_directory.router)
app.include_router(branch_cash_day.router)
app.include_router(district_accountant_member_directory.router)
app.include_router(account_product_codes.router)
app.include_router(account_applications.router)
app.include_router(fixed_deposit_cheque_workflow.router)
app.include_router(approved_fixed_deposit_accounts.router)
app.include_router(savings_cash_workflow.router)
app.include_router(employees.router)
app.include_router(offices.router)
app.include_router(cost_centres.router)
app.include_router(loan_schemes.router)
app.include_router(investment_schemes.router)
app.include_router(investment_enrollments.router)
app.include_router(deposit_schemes.router)
app.include_router(savings_schemes.router)
app.include_router(staff_schemes.router)
app.include_router(member_registration_settings.router)
app.include_router(member_registration.router)
app.include_router(dashboard.router)
app.include_router(roles.router)
app.include_router(share_setting.router)
app.include_router(shares.router)
app.include_router(shares_online_flow.router)
app.include_router(staff_applications.router)
app.include_router(super_admin_directory.router)
app.include_router(superadmin_branch_reports.router)
app.include_router(staff_activity_history.router)

# Agriculture module
app.include_router(agriculture_farmers.router)
app.include_router(agriculture_land_details.router)
app.include_router(agriculture_crops.router)
app.include_router(agriculture_input_categories.router)
app.include_router(agriculture_inputs.router)
app.include_router(cultivations.router)
app.include_router(cultivation_inputs.router)
app.include_router(cultivation_expenses.router)
app.include_router(harvests.router)
app.include_router(trade.router)
app.include_router(agriculture_loan_schemes.router)
app.include_router(agriculture_loan_applications.router)
app.include_router(agriculture_loan_verifications.router)
app.include_router(agriculture_loan_approvals.router,)


@app.get("/", include_in_schema=False)
def health():
    return {"status": "ok"}


_default_openapi = app.openapi
_member_registration_tags = {
    "Member Registration - Shared Staff APIs",
    "Approved Member Directory APIs",
    "Staff - Referral APIs",
    "Branch Accountant - Payment Review APIs",
    "District Accountant - Online Payment APIs",
    "Cashier - Cash Receipt APIs",
    "Branch Manager - Final Approval APIs",
}


def openapi_without_member_registration_summaries():
    schema = _default_openapi()
    for path, path_item in schema.get("paths", {}).items():
        for method, operation in path_item.items():
            if not isinstance(operation, dict):
                continue
            if path == "/member-registration/applications" and method == "post":
                continue
            if _member_registration_tags.intersection(operation.get("tags", [])):
                operation.pop("summary", None)
                operation.pop("description", None)
    app.openapi_schema = schema
    return schema


app.openapi = openapi_without_member_registration_summaries