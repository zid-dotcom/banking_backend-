from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.account_application import FixedDepositAccountApplication
from app.models.branch_cash_day import BranchCashTransaction
from app.models.deposit_scheme import DepositScheme
from app.models.fixed_deposit_account import FixedDepositAccount
from app.models.fixed_deposit_application_review import (
    FixedDepositApplicationReview,
)
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.savings_account import SavingsAccount
from app.models.user import User
from app.schemas.account_application import AccountApplicationOut
from app.schemas.approved_fixed_deposit_accounts import (
    ApprovedFixedDepositAccountListOut,
    ApprovedFixedDepositAccountOut,
)
from app.schemas.savings_cash_workflow import SavingsCashActorOut
from app.services.account_application_service import _submitter_out
from app.services.fixed_deposit_cash_workflow_service import (
    _reviews_out,
    _workflow_stage,
)
from app.services.object_storage_service import create_private_download_url
from app.services.savings_cash_workflow_service import _branch_for_staff


def _approved_fd_query(
    db: Session,
    branch_id: int | None,
):
    query = (
        db.query(
            FixedDepositAccountApplication,
            FixedDepositAccount,
            Office,
        )
        .join(
            FixedDepositAccount,
            FixedDepositAccount.application_id
            == FixedDepositAccountApplication.id,
        )
        .join(Office, Office.id == FixedDepositAccount.branch_office_id)
        .filter(
            FixedDepositAccountApplication.application_status == "approved",
            FixedDepositAccountApplication.branch_office_id
            == FixedDepositAccount.branch_office_id,
            FixedDepositAccountApplication.member_application_id
            == FixedDepositAccount.member_application_id,
        )
    )
    if branch_id is not None:
        query = query.filter(
            FixedDepositAccountApplication.branch_office_id == branch_id
        )
    return query


def _super_admin_branch_id(db: Session, branch_code: str | None) -> int | None:
    if branch_code is None:
        return None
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
    return branch.id


async def _approved_account_out(
    db: Session,
    application: FixedDepositAccountApplication,
    account: FixedDepositAccount,
    branch: Office,
    reviews: list[FixedDepositApplicationReview],
    cash_transaction_code: str | None,
    actor_cache: dict[int, SavingsCashActorOut],
) -> ApprovedFixedDepositAccountOut:
    member = db.get(MemberApplication, application.member_application_id)
    scheme = db.get(DepositScheme, application.scheme_id)
    submitter = db.get(User, application.submitted_by)
    if not member or not member.member_code or not scheme or not submitter:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Approved Fixed Deposit has incomplete related records",
        )
    source_savings_account = (
        db.get(SavingsAccount, application.source_savings_account_id)
        if application.source_savings_account_id
        else None
    )
    if (
        application.payment_method == "savings_transfer"
        and source_savings_account is None
    ):
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Approved Savings-to-FD transfer has no source Savings account",
        )

    payment_screenshot_url = (
        await create_private_download_url(application.payment_proof_key)
        if application.payment_proof_key
        else None
    )
    nominee_front_url = (
        await create_private_download_url(application.nominee_aadhaar_front_key)
        if application.nominee_aadhaar_front_key
        else None
    )
    nominee_back_url = (
        await create_private_download_url(application.nominee_aadhaar_back_key)
        if application.nominee_aadhaar_back_key
        else None
    )
    base = AccountApplicationOut(
        application_code=application.application_code,
        account_type="fixed_deposit",
        member_code=member.member_code,
        member_name=member.full_name,
        scheme_code=scheme.code,
        scheme_name=scheme.name,
        deposit_amount=application.deposit_amount,
        payment_method=application.payment_method,
        payment_transaction_id=application.payment_transaction_id,
        savings_account_number=(
            source_savings_account.account_number
            if source_savings_account
            else None
        ),
        payment_screenshot_attached=application.payment_proof_key is not None,
        payment_screenshot_url=payment_screenshot_url,
        nominee_name=application.nominee_name,
        nominee_relationship=application.nominee_relationship,
        nominee_date_of_birth=application.nominee_date_of_birth,
        nominee_aadhaar_last4=application.nominee_aadhaar_last4,
        nominee_aadhaar_front_url=nominee_front_url,
        nominee_aadhaar_back_url=nominee_back_url,
        nominee_pan_last4=application.nominee_pan_last4,
        interest_payout_frequency=scheme.interest_payout_frequency,
        auto_renewal_requested=application.auto_renewal_requested,
        submitted_by=_submitter_out(db, submitter),
        application_status=application.application_status,
        created_at=application.created_at,
    )
    return ApprovedFixedDepositAccountOut(
        **base.model_dump(),
        workflow_stage=_workflow_stage(application, reviews),
        workflow_audit=_reviews_out(db, application, reviews, actor_cache),
        cash_transaction_code=cash_transaction_code,
        account_number=account.account_number,
        payment_status=(
            "debited_and_credited"
            if application.payment_method == "savings_transfer"
            else None
        ),
        branch_code=branch.code,
        branch_name=branch.name,
    )


async def _list_approved_accounts(
    db: Session,
    branch_id: int | None,
    limit: int,
    offset: int,
) -> ApprovedFixedDepositAccountListOut:
    query = _approved_fd_query(db, branch_id)
    total = query.count()
    rows = (
        query.order_by(FixedDepositAccount.opened_at.desc(), FixedDepositAccount.id.desc())
        .offset(offset)
        .limit(limit)
        .all()
    )
    if not rows:
        return ApprovedFixedDepositAccountListOut(
            items=[],
            total=total,
            limit=limit,
            offset=offset,
        )

    application_ids = [application.id for application, _, _ in rows]
    review_rows = (
        db.query(FixedDepositApplicationReview)
        .filter(
            FixedDepositApplicationReview.application_id.in_(application_ids)
        )
        .order_by(FixedDepositApplicationReview.id)
        .all()
    )
    reviews_by_application: dict[int, list[FixedDepositApplicationReview]] = {}
    for review in review_rows:
        reviews_by_application.setdefault(review.application_id, []).append(review)

    cash_transactions = (
        db.query(BranchCashTransaction)
        .filter(
            BranchCashTransaction.fixed_deposit_application_id.in_(application_ids)
        )
        .order_by(BranchCashTransaction.id)
        .all()
    )
    cash_transaction_codes = {}
    for transaction in cash_transactions:
        cash_transaction_codes.setdefault(
            transaction.fixed_deposit_application_id,
            transaction.transaction_code,
        )

    actor_cache: dict[int, SavingsCashActorOut] = {}
    items = [
        await _approved_account_out(
            db,
            application,
            account,
            branch,
            reviews_by_application.get(application.id, []),
            cash_transaction_codes.get(application.id),
            actor_cache,
        )
        for application, account, branch in rows
    ]
    return ApprovedFixedDepositAccountListOut(
        items=items,
        total=total,
        limit=limit,
        offset=offset,
    )


async def list_branch_accountant_approved_accounts(
    db: Session,
    accountant: User,
    limit: int,
    offset: int,
) -> ApprovedFixedDepositAccountListOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    return await _list_approved_accounts(db, branch.id, limit, offset)


async def list_branch_manager_approved_accounts(
    db: Session,
    manager: User,
    limit: int,
    offset: int,
) -> ApprovedFixedDepositAccountListOut:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    return await _list_approved_accounts(db, branch.id, limit, offset)


async def list_super_admin_approved_accounts(
    db: Session,
    branch_code: str | None,
    limit: int,
    offset: int,
) -> ApprovedFixedDepositAccountListOut:
    branch_id = _super_admin_branch_id(db, branch_code)
    return await _list_approved_accounts(db, branch_id, limit, offset)
