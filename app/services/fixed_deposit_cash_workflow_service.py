import logging
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.account_application import FixedDepositAccountApplication
from app.models.branch_cash_day import BranchCashTransaction
from app.models.deposit_scheme import DepositScheme
from app.models.fixed_deposit_account import FixedDepositAccount
from app.models.fixed_deposit_application_review import (
    FixedDepositApplicationReview,
)
from app.models.member_application import MemberApplication
from app.models.user import User
from app.schemas.account_application import AccountApplicationOut
from app.schemas.fixed_deposit_cash_workflow import (
    FixedDepositCashAccountantDecision,
    FixedDepositCashApplicationOut,
    FixedDepositCashierDecision,
    FixedDepositCashManagerDecision,
)
from app.schemas.savings_cash_workflow import (
    SavingsCashActorOut,
    SavingsCashReviewOut,
)
from app.services.account_application_service import _submitter_out
from app.services.account_number_service import generate_account_number
from app.services.branch_cash_workflow_receipt_service import (
    record_cashier_workflow_payment,
)
from app.services.cost_centre_service import lock_cost_centre_for_branch
from app.services.object_storage_service import create_private_download_url
from app.services.savings_cash_workflow_service import (
    _actor_out,
    _branch_for_staff,
)

logger = logging.getLogger(__name__)


def _review_rows(
    db: Session,
    application_id: int,
) -> list[FixedDepositApplicationReview]:
    return (
        db.query(FixedDepositApplicationReview)
        .filter(FixedDepositApplicationReview.application_id == application_id)
        .order_by(FixedDepositApplicationReview.id)
        .all()
    )


def _workflow_stage(
    application: FixedDepositAccountApplication,
    reviews: list[FixedDepositApplicationReview],
) -> str:
    if application.application_status in {"approved", "rejected"}:
        return application.application_status
    if not reviews:
        return "cashier_pending"
    latest = reviews[-1]
    if latest.stage == "cashier":
        return (
            "accountant_pending"
            if latest.decision == "received"
            else "cashier_pending"
        )
    if latest.stage == "accountant":
        return (
            "manager_pending"
            if latest.decision == "approved"
            else "accountant_pending"
        )
    raise HTTPException(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "Fixed Deposit application has an invalid cash workflow history",
    )


def _reviews_out(
    db: Session,
    application: FixedDepositAccountApplication,
    reviews: list[FixedDepositApplicationReview],
    actor_cache: dict[int, SavingsCashActorOut],
) -> list[SavingsCashReviewOut]:
    submitter = _actor_out(db, application.submitted_by, actor_cache)
    if submitter is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Fixed Deposit application has no submitting staff member",
        )
    result = [
        SavingsCashReviewOut(
            stage="submission",
            decision="submitted",
            reviewed_by=submitter,
            reviewed_at=application.created_at,
            note=None,
        )
    ]
    for review in reviews:
        actor = _actor_out(db, review.reviewed_by_user_id, actor_cache)
        if actor is None:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Fixed Deposit workflow review has no reviewing staff member",
            )
        result.append(
            SavingsCashReviewOut(
                stage=review.stage,
                decision=review.decision,
                reviewed_by=actor,
                reviewed_at=review.reviewed_at,
                note=review.note,
            )
        )
    return result


async def _application_out(
    db: Session,
    application: FixedDepositAccountApplication,
    reviews: list[FixedDepositApplicationReview],
) -> FixedDepositCashApplicationOut:
    member = db.get(MemberApplication, application.member_application_id)
    scheme = db.get(DepositScheme, application.scheme_id)
    submitter = db.get(User, application.submitted_by)
    if not member or not member.member_code or not scheme or not submitter:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Fixed Deposit application has incomplete related records",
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
    cash_transaction = (
        db.query(BranchCashTransaction)
        .filter(
            BranchCashTransaction.fixed_deposit_application_id == application.id
        )
        .first()
    )
    fixed_deposit_account = (
        db.query(FixedDepositAccount)
        .filter(FixedDepositAccount.application_id == application.id)
        .first()
    )
    actor_cache: dict[int, SavingsCashActorOut] = {}
    return FixedDepositCashApplicationOut(
        **base.model_dump(),
        workflow_stage=_workflow_stage(application, reviews),
        workflow_audit=_reviews_out(
            db,
            application,
            reviews,
            actor_cache,
        ),
        cash_transaction_code=(
            cash_transaction.transaction_code if cash_transaction else None
        ),
        account_number=(
            fixed_deposit_account.account_number
            if fixed_deposit_account
            else None
        ),
    )


def _pending_applications(
    db: Session,
    staff: User,
    role_code: str,
    expected_stage: str,
) -> list[tuple[FixedDepositAccountApplication, list[FixedDepositApplicationReview]]]:
    branch = _branch_for_staff(db, staff, role_code)
    applications = (
        db.query(FixedDepositAccountApplication)
        .filter(
            FixedDepositAccountApplication.branch_office_id == branch.id,
            FixedDepositAccountApplication.application_status == "pending",
            FixedDepositAccountApplication.payment_method == "cash",
        )
        .order_by(FixedDepositAccountApplication.created_at)
        .all()
    )
    if not applications:
        return []
    review_rows = (
        db.query(FixedDepositApplicationReview)
        .filter(
            FixedDepositApplicationReview.application_id.in_(
                [application.id for application in applications]
            )
        )
        .order_by(FixedDepositApplicationReview.id)
        .all()
    )
    reviews_by_application: dict[int, list[FixedDepositApplicationReview]] = {}
    for review in review_rows:
        reviews_by_application.setdefault(review.application_id, []).append(review)
    return [
        (application, reviews)
        for application in applications
        if _workflow_stage(
            application,
            reviews := reviews_by_application.get(application.id, []),
        )
        == expected_stage
    ]


async def _list_pending(
    db: Session,
    staff: User,
    role_code: str,
    expected_stage: str,
) -> list[FixedDepositCashApplicationOut]:
    return [
        await _application_out(db, application, reviews)
        for application, reviews in _pending_applications(
            db,
            staff,
            role_code,
            expected_stage,
        )
    ]


async def list_cashier_pending(
    db: Session,
    cashier: User,
) -> list[FixedDepositCashApplicationOut]:
    return await _list_pending(db, cashier, "CASHIER", "cashier_pending")


async def list_accountant_pending(
    db: Session,
    accountant: User,
) -> list[FixedDepositCashApplicationOut]:
    return await _list_pending(
        db,
        accountant,
        "BRANCH_ACCOUNTANT",
        "accountant_pending",
    )


async def list_manager_pending(
    db: Session,
    manager: User,
) -> list[FixedDepositCashApplicationOut]:
    return await _list_pending(db, manager, "BRANCH_MANAGER", "manager_pending")


def _locked_pending_application(
    db: Session,
    application_code: str,
    branch_id: int,
) -> FixedDepositAccountApplication:
    application = (
        db.query(FixedDepositAccountApplication)
        .filter(
            FixedDepositAccountApplication.application_code == application_code,
            FixedDepositAccountApplication.branch_office_id == branch_id,
            FixedDepositAccountApplication.application_status == "pending",
            FixedDepositAccountApplication.payment_method == "cash",
        )
        .with_for_update()
        .first()
    )
    if application is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Pending cash Fixed Deposit application not found in your branch",
        )
    return application


def _save_review(
    db: Session,
    review: FixedDepositApplicationReview,
) -> None:
    db.add(review)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Fixed Deposit workflow changed concurrently; reload and retry",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save Fixed Deposit workflow review")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save Fixed Deposit workflow review",
        ) from exc


async def review_cash_receipt(
    db: Session,
    application_code: str,
    decision: FixedDepositCashierDecision,
    cashier: User,
) -> FixedDepositCashApplicationOut:
    branch = _branch_for_staff(db, cashier, "CASHIER")
    application = _locked_pending_application(db, application_code, branch.id)
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) != "cashier_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Fixed Deposit application is not awaiting Cashier receipt",
        )
    if decision.status == "received":
        try:
            lock_cost_centre_for_branch(db, branch.id)
            record_cashier_workflow_payment(
                db,
                cashier,
                branch.id,
                "fixed_deposit_payment",
                application.deposit_amount,
                application.application_code,
                decision.note,
                fixed_deposit_application_id=application.id,
            )
        except HTTPException:
            db.rollback()
            raise
    _save_review(
        db,
        FixedDepositApplicationReview(
            application_id=application.id,
            stage="cashier",
            decision=decision.status,
            reviewed_by_user_id=cashier.id,
            reviewed_at=datetime.utcnow(),
            note=decision.note.strip() if decision.note else None,
        ),
    )
    return await _application_out(db, application, _review_rows(db, application.id))


async def review_cash_as_accountant(
    db: Session,
    application_code: str,
    decision: FixedDepositCashAccountantDecision,
    accountant: User,
) -> FixedDepositCashApplicationOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    application = _locked_pending_application(db, application_code, branch.id)
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) != "accountant_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Fixed Deposit cash is not awaiting Branch Accountant review",
        )
    cashier_review = next(
        (
            review
            for review in reversed(reviews)
            if review.stage == "cashier" and review.decision == "received"
        ),
        None,
    )
    if cashier_review and cashier_review.reviewed_by_user_id == accountant.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The staff member who received the cash cannot approve it",
        )
    _save_review(
        db,
        FixedDepositApplicationReview(
            application_id=application.id,
            stage="accountant",
            decision=decision.status,
            reviewed_by_user_id=accountant.id,
            reviewed_at=datetime.utcnow(),
            note=decision.note.strip() if decision.note else None,
        ),
    )
    return await _application_out(db, application, _review_rows(db, application.id))


async def decide_as_manager(
    db: Session,
    application_code: str,
    decision: FixedDepositCashManagerDecision,
    manager: User,
) -> FixedDepositCashApplicationOut:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    application = _locked_pending_application(db, application_code, branch.id)
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) != "manager_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Fixed Deposit application is not awaiting Branch Manager approval",
        )
    if decision.status == "approved":
        existing_account = (
            db.query(FixedDepositAccount)
            .filter(FixedDepositAccount.application_id == application.id)
            .first()
        )
        if existing_account:
            db.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "A Fixed Deposit account already exists for this application",
            )
        try:
            account_number = generate_account_number(
                db,
                application.branch_office_id,
                "fixed_deposit",
            )
        except HTTPException:
            db.rollback()
            raise
        account = FixedDepositAccount(
            account_number=account_number,
            application_id=application.id,
            member_application_id=application.member_application_id,
            scheme_id=application.scheme_id,
            branch_office_id=application.branch_office_id,
            principal_amount=application.deposit_amount,
            auto_renewal_requested=application.auto_renewal_requested,
            opened_by_user_id=manager.id,
        )
        db.add(account)
        application.application_status = "approved"
    else:
        application.application_status = "rejected"
    review = FixedDepositApplicationReview(
        application_id=application.id,
        stage="manager",
        decision=decision.status,
        reviewed_by_user_id=manager.id,
        reviewed_at=datetime.utcnow(),
        note=decision.note.strip() if decision.note else None,
    )
    db.add(review)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Could not create the Fixed Deposit account because its number or "
            "application is already assigned",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save Fixed Deposit Manager decision")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save Fixed Deposit Manager decision",
        ) from exc
    db.refresh(application)
    return await _application_out(db, application, _review_rows(db, application.id))
