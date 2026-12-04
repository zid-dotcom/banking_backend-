import logging
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.account_application import SavingsAccountApplication
from app.models.account_product_code import AccountProductCode
from app.models.employee import Employee
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.role import Role
from app.models.savings_account import (
    AccountNumberCounter,
    SavingsAccount,
    SavingsAccountTransaction,
    SavingsCashApplicationReview,
)
from app.models.savings_scheme import SavingsScheme
from app.models.user import User
from app.schemas.account_application import AccountApplicationOut
from app.schemas.savings_cash_workflow import (
    CashWorkflowHistoryOut,
    SavingsCashAccountantDecision,
    SavingsCashActorOut,
    SavingsCashApplicationOut,
    SavingsCashManagerDecision,
    SavingsCashReviewDecision,
    SavingsCashReviewOut,
    SavingsOnlinePaymentDecision,
)
from app.services.cost_centre_service import lock_cost_centre_for_branch
from app.services.object_storage_service import create_private_download_url

logger = logging.getLogger(__name__)
_BUSINESS_TIMEZONE = ZoneInfo("Asia/Kolkata")


def _role_code(db: Session, user: User) -> str:
    role = db.get(Role, user.role_id)
    if not role:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Workflow user role was not found",
        )
    return role.code


def _branch_for_staff(db: Session, user: User, expected_role: str) -> Office:
    if _role_code(db, user) != expected_role:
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


def _actor_out(
    db: Session,
    user_id: int | None,
    cache: dict[int, SavingsCashActorOut] | None = None,
) -> SavingsCashActorOut | None:
    if user_id is None:
        return None
    if cache is not None and user_id in cache:
        return cache[user_id]

    user = db.get(User, user_id)
    if not user:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Workflow audit references a missing user",
        )
    role = db.get(Role, user.role_id)
    if not role:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Workflow audit references a user without a role",
        )
    employee = db.get(Employee, user.employee_id) if user.employee_id else None
    actor = SavingsCashActorOut(
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        staff_code=employee.employee_code if employee else user.username,
        role=role.name,
        role_code=role.code,
    )
    if cache is not None:
        cache[user_id] = actor
    return actor


def _review_rows(
    db: Session,
    application_id: int,
) -> list[SavingsCashApplicationReview]:
    return (
        db.query(SavingsCashApplicationReview)
        .filter(SavingsCashApplicationReview.application_id == application_id)
        .order_by(SavingsCashApplicationReview.id)
        .all()
    )


def _workflow_stage(
    application: SavingsAccountApplication,
    reviews: list[SavingsCashApplicationReview],
) -> Literal[
    "cashier_pending",
    "accountant_pending",
    "online_accountant_pending",
    "online_accountant_forward_manager",
    "district_accountant_pending",
    "online_accountant_after_district",
    "online_manager_pending",
    "manager_pending",
    "approved",
    "rejected",
]:
    if application.application_status in {"approved", "rejected"}:
        return application.application_status
    if not reviews:
        return (
            "online_accountant_pending"
            if application.payment_method == "online"
            else "cashier_pending"
        )

    last_review = reviews[-1]
    if application.payment_method == "online":
        if last_review.stage == "online_accountant":
            return (
                "online_accountant_forward_manager"
                if last_review.decision == "credited"
                else "online_accountant_pending"
            )
        if last_review.stage == "district_forward":
            return "district_accountant_pending"
        if last_review.stage == "district_accountant":
            return "online_accountant_after_district"
        if last_review.stage == "branch_manager_forward":
            return "online_manager_pending"
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Pending online Savings application has an invalid workflow history",
        )

    if last_review.stage == "cashier":
        return (
            "accountant_pending"
            if last_review.decision == "received"
            else "cashier_pending"
        )
    if last_review.stage == "accountant":
        return (
            "manager_pending"
            if last_review.decision == "approved"
            else "accountant_pending"
        )
    raise HTTPException(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "Pending Savings application has an invalid workflow history",
    )


def _savings_payment_status(
    application: SavingsAccountApplication,
    reviews: list[SavingsCashApplicationReview],
    account_opened: bool,
) -> str:
    if application.application_status == "rejected":
        return "rejected"
    if account_opened:
        return "credited"

    for review in reversed(reviews):
        if application.payment_method == "online":
            if review.stage == "online_accountant":
                return review.decision
            if review.stage == "district_forward":
                return "awaiting_district_verification"
            if review.stage == "district_accountant":
                return f"district_{review.decision}"
            if review.stage == "branch_manager_forward":
                return "credited"
        elif review.stage == "cashier":
            return (
                "cash_received"
                if review.decision == "received"
                else "cash_not_received"
            )
        elif review.stage == "accountant":
            return (
                "cash_approved"
                if review.decision == "approved"
                else "cash_not_approved"
            )
    return (
        "pending_verification"
        if application.payment_method == "online"
        else "cash_pending_cashier"
    )


def _reviews_out(
    db: Session,
    reviews: list[SavingsCashApplicationReview],
    actor_cache: dict[int, SavingsCashActorOut] | None = None,
) -> list[SavingsCashReviewOut]:
    result = []
    for review in reviews:
        actor = _actor_out(db, review.reviewed_by_user_id, actor_cache)
        if actor is None:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Workflow review has no reviewing staff member",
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
    application: SavingsAccountApplication,
    reviews: list[SavingsCashApplicationReview],
    actor_cache: dict[int, SavingsCashActorOut] | None = None,
) -> SavingsCashApplicationOut:
    member = db.get(MemberApplication, application.member_application_id)
    scheme = db.get(SavingsScheme, application.scheme_id)
    submitter = _actor_out(db, application.submitted_by, actor_cache)
    if not member or not member.member_code or not scheme or not submitter:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Savings application has incomplete related records",
        )

    account = (
        db.query(SavingsAccount)
        .filter(SavingsAccount.application_id == application.id)
        .first()
    )
    transaction = (
        db.query(SavingsAccountTransaction)
        .filter(SavingsAccountTransaction.application_id == application.id)
        .first()
    )
    if account and not transaction:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Savings account is missing its opening-deposit ledger entry",
        )
    base = AccountApplicationOut(
        application_code=application.application_code,
        account_type="savings",
        member_code=member.member_code,
        member_name=member.full_name,
        scheme_code=scheme.code,
        scheme_name=scheme.name,
        deposit_amount=application.deposit_amount,
        payment_method=application.payment_method,
        payment_transaction_id=application.payment_transaction_id,
        payment_screenshot_attached=application.payment_proof_key is not None,
        payment_screenshot_url=(
            await create_private_download_url(application.payment_proof_key)
            if application.payment_proof_key
            else None
        ),
        nominee_name=application.nominee_name,
        nominee_relationship=application.nominee_relationship,
        nominee_date_of_birth=application.nominee_date_of_birth,
        nominee_aadhaar_last4=application.nominee_aadhaar_last4,
        submitted_by=submitter.model_dump(
            include={"name", "role", "role_code", "staff_code"}
        ),
        application_status=application.application_status,
        created_at=application.created_at,
    )
    return SavingsCashApplicationOut(
        **base.model_dump(),
        workflow_stage=_workflow_stage(application, reviews),
        workflow_audit=_reviews_out(db, reviews, actor_cache),
        payment_status=_savings_payment_status(
            application,
            reviews,
            account is not None,
        ),
        account_credit_status="credited" if transaction else "not_credited",
        account_number=account.account_number if account else None,
        account_balance=account.balance if account else None,
        credited_amount=transaction.amount if transaction else None,
    )


def _list_stage_applications(
    db: Session,
    user: User,
    role_code: str,
    stage: str,
    payment_method: str = "cash",
) -> list[tuple[SavingsAccountApplication, list[SavingsCashApplicationReview]]]:
    branch = _branch_for_staff(db, user, role_code)
    applications = (
        db.query(SavingsAccountApplication)
        .filter(
            SavingsAccountApplication.branch_office_id == branch.id,
            SavingsAccountApplication.application_status == "pending",
            SavingsAccountApplication.payment_method == payment_method,
        )
        .order_by(SavingsAccountApplication.created_at)
        .all()
    )
    if not applications:
        return []

    reviews = (
        db.query(SavingsCashApplicationReview)
        .filter(
            SavingsCashApplicationReview.application_id.in_(
                [application.id for application in applications]
            )
        )
        .order_by(SavingsCashApplicationReview.id)
        .all()
    )
    reviews_by_application: dict[int, list[SavingsCashApplicationReview]] = {}
    for review in reviews:
        reviews_by_application.setdefault(review.application_id, []).append(review)

    result = []
    for application in applications:
        application_reviews = reviews_by_application.get(application.id, [])
        if _workflow_stage(application, application_reviews) == stage:
            result.append((application, application_reviews))
    return result


async def _list_pending_stage(
    db: Session,
    user: User,
    role_code: str,
    stage: str,
    payment_method: str = "cash",
) -> list[SavingsCashApplicationOut]:
    pending = _list_stage_applications(
        db,
        user,
        role_code,
        stage,
        payment_method,
    )
    actor_cache: dict[int, SavingsCashActorOut] = {}
    return [
        await _application_out(db, application, reviews, actor_cache)
        for application, reviews in pending
    ]


async def list_cashier_pending_savings_applications(
    db: Session,
    cashier: User,
) -> list[SavingsCashApplicationOut]:
    return await _list_pending_stage(
        db,
        cashier,
        "CASHIER",
        "cashier_pending",
    )


async def list_accountant_pending_savings_applications(
    db: Session,
    accountant: User,
) -> list[SavingsCashApplicationOut]:
    return await _list_pending_stage(
        db,
        accountant,
        "BRANCH_ACCOUNTANT",
        "accountant_pending",
    )


async def list_accountant_pending_online_savings_applications(
    db: Session,
    accountant: User,
) -> list[SavingsCashApplicationOut]:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    applications = (
        db.query(SavingsAccountApplication)
        .filter(
            SavingsAccountApplication.branch_office_id == branch.id,
            SavingsAccountApplication.application_status == "pending",
            SavingsAccountApplication.payment_method == "online",
        )
        .order_by(SavingsAccountApplication.created_at)
        .all()
    )
    reviews_by_application = _reviews_by_application(
        db,
        [application.id for application in applications],
    )
    actionable_stages = {
        "online_accountant_pending",
        "online_accountant_forward_manager",
        "online_accountant_after_district",
    }
    actor_cache: dict[int, SavingsCashActorOut] = {}
    result = []
    for application in applications:
        application_reviews = reviews_by_application.get(application.id, [])
        if _workflow_stage(application, application_reviews) in actionable_stages:
            result.append(
                await _application_out(
                    db,
                    application,
                    application_reviews,
                    actor_cache,
                )
            )
    return result


def _reviews_by_application(
    db: Session,
    application_ids: list[int],
) -> dict[int, list[SavingsCashApplicationReview]]:
    if not application_ids:
        return {}
    reviews = (
        db.query(SavingsCashApplicationReview)
        .filter(SavingsCashApplicationReview.application_id.in_(application_ids))
        .order_by(SavingsCashApplicationReview.id)
        .all()
    )
    grouped: dict[int, list[SavingsCashApplicationReview]] = {}
    for review in reviews:
        grouped.setdefault(review.application_id, []).append(review)
    return grouped


async def list_branch_pending_savings_applications(
    db: Session,
    staff: User,
) -> list[SavingsCashApplicationOut]:
    branch = db.get(Office, staff.office_id)
    if (
        not branch
        or branch.office_type != "branch"
        or not is_office_active(db, branch.id)
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to an active branch to access account applications",
        )
    applications = (
        db.query(SavingsAccountApplication)
        .filter(
            SavingsAccountApplication.branch_office_id == branch.id,
            SavingsAccountApplication.application_status == "pending",
        )
        .order_by(SavingsAccountApplication.created_at)
        .all()
    )
    reviews_by_application = _reviews_by_application(
        db,
        [application.id for application in applications],
    )
    actor_cache: dict[int, SavingsCashActorOut] = {}
    return [
        await _application_out(
            db,
            application,
            reviews_by_application.get(application.id, []),
            actor_cache,
        )
        for application in applications
    ]


def _district_for_staff(db: Session, accountant: User) -> Office:
    if _role_code(db, accountant) != "DISTRICT_ACCOUNTANT":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Role is not allowed")
    district = db.get(Office, accountant.office_id)
    if (
        not district
        or district.office_type != "district"
        or not is_office_active(db, district.id)
    ):
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Your account must be assigned to an active district office",
        )
    return district


async def list_district_pending_online_savings_applications(
    db: Session,
    district_accountant: User,
) -> list[SavingsCashApplicationOut]:
    district = _district_for_staff(db, district_accountant)
    applications = (
        db.query(SavingsAccountApplication)
        .join(Office, Office.id == SavingsAccountApplication.branch_office_id)
        .filter(
            Office.district_id == district.id,
            SavingsAccountApplication.application_status == "pending",
            SavingsAccountApplication.payment_method == "online",
        )
        .order_by(SavingsAccountApplication.created_at)
        .all()
    )
    reviews_by_application = _reviews_by_application(
        db,
        [application.id for application in applications],
    )
    actor_cache: dict[int, SavingsCashActorOut] = {}
    result = []
    for application in applications:
        application_reviews = reviews_by_application.get(application.id, [])
        if _workflow_stage(application, application_reviews) == "district_accountant_pending":
            result.append(
                await _application_out(
                    db,
                    application,
                    application_reviews,
                    actor_cache,
                )
            )
    return result


async def list_manager_pending_savings_applications(
    db: Session,
    manager: User,
) -> list[SavingsCashApplicationOut]:
    return await _list_pending_stage(
        db,
        manager,
        "BRANCH_MANAGER",
        "manager_pending",
    )


async def list_manager_pending_online_savings_applications(
    db: Session,
    manager: User,
) -> list[SavingsCashApplicationOut]:
    return await _list_pending_stage(
        db,
        manager,
        "BRANCH_MANAGER",
        "online_manager_pending",
        "online",
    )


async def list_manager_approved_savings_applications(
    db: Session,
    manager: User,
) -> list[SavingsCashApplicationOut]:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    applications = (
        db.query(SavingsAccountApplication)
        .filter(
            SavingsAccountApplication.branch_office_id == branch.id,
            SavingsAccountApplication.payment_method == "cash",
            SavingsAccountApplication.application_status == "approved",
        )
        .order_by(SavingsAccountApplication.created_at.desc())
        .all()
    )
    if not applications:
        return []
    reviews = (
        db.query(SavingsCashApplicationReview)
        .filter(
            SavingsCashApplicationReview.application_id.in_(
                [application.id for application in applications]
            )
        )
        .order_by(SavingsCashApplicationReview.id)
        .all()
    )
    reviews_by_application: dict[int, list[SavingsCashApplicationReview]] = {}
    for review in reviews:
        reviews_by_application.setdefault(review.application_id, []).append(review)

    actor_cache: dict[int, SavingsCashActorOut] = {}
    return [
        await _application_out(
            db,
            application,
            reviews_by_application.get(application.id, []),
            actor_cache,
        )
        for application in applications
    ]


async def list_manager_approved_online_savings_applications(
    db: Session,
    manager: User,
) -> list[SavingsCashApplicationOut]:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    applications = (
        db.query(SavingsAccountApplication)
        .filter(
            SavingsAccountApplication.branch_office_id == branch.id,
            SavingsAccountApplication.payment_method == "online",
            SavingsAccountApplication.application_status == "approved",
        )
        .order_by(SavingsAccountApplication.created_at.desc())
        .all()
    )
    reviews_by_application = _reviews_by_application(
        db,
        [application.id for application in applications],
    )
    actor_cache: dict[int, SavingsCashActorOut] = {}
    return [
        await _application_out(
            db,
            application,
            reviews_by_application.get(application.id, []),
            actor_cache,
        )
        for application in applications
    ]


def _locked_application(
    db: Session,
    application_code: str,
    branch_id: int,
    payment_method: str = "cash",
) -> SavingsAccountApplication:
    application = (
        db.query(SavingsAccountApplication)
        .filter(
            SavingsAccountApplication.application_code == application_code,
            SavingsAccountApplication.branch_office_id == branch_id,
            SavingsAccountApplication.payment_method == payment_method,
        )
        .with_for_update()
        .first()
    )
    if not application:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Cash Savings application not found")
    if application.application_status != "pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Savings application has already reached a final decision",
        )
    return application


def _require_stage(
    application: SavingsAccountApplication,
    reviews: list[SavingsCashApplicationReview],
    expected: str,
) -> None:
    actual = _workflow_stage(application, reviews)
    if actual != expected:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Savings application is not awaiting {expected.replace('_', ' ')}",
        )


def _save_review(db: Session, review: SavingsCashApplicationReview) -> None:
    db.add(review)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Savings workflow changed concurrently; reload and retry",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save Savings cash workflow review")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save Savings workflow review",
        ) from exc


async def review_savings_online_payment_as_accountant(
    db: Session,
    application_code: str,
    decision: SavingsOnlinePaymentDecision,
    accountant: User,
) -> SavingsCashApplicationOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    application = _locked_online_application(db, application_code, branch_id=branch.id)
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) not in {
        "online_accountant_pending",
        "online_accountant_after_district",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online Savings application is not awaiting Branch Accountant verification",
        )
    if decision.status == "credited":
        try:
            lock_cost_centre_for_branch(db, branch.id)
        except HTTPException:
            db.rollback()
            raise
    _save_review(
        db,
        SavingsCashApplicationReview(
            application_id=application.id,
            stage="online_accountant",
            decision=decision.status,
            reviewed_by_user_id=accountant.id,
            reviewed_at=datetime.utcnow(),
            note=decision.note.strip() if decision.note else None,
        ),
    )
    db.refresh(application)
    return await _application_out(db, application, _review_rows(db, application.id))


def _locked_online_application(
    db: Session,
    application_code: str,
    *,
    branch_id: int | None = None,
    district_id: int | None = None,
) -> SavingsAccountApplication:
    query = (
        db.query(SavingsAccountApplication)
        .join(Office, Office.id == SavingsAccountApplication.branch_office_id)
        .filter(
            SavingsAccountApplication.application_code == application_code,
            SavingsAccountApplication.payment_method == "online",
            SavingsAccountApplication.application_status == "pending",
        )
    )
    if branch_id is not None:
        query = query.filter(SavingsAccountApplication.branch_office_id == branch_id)
    if district_id is not None:
        query = query.filter(Office.district_id == district_id)
    application = query.with_for_update().first()
    if not application:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Pending online Savings application not found in your office",
        )
    return application


def _active_district_accountant_exists(db: Session, district_id: int) -> bool:
    accountants = (
        db.query(User)
        .join(Role, Role.id == User.role_id)
        .filter(
            User.office_id == district_id,
            User.is_active.is_(True),
            Role.code == "DISTRICT_ACCOUNTANT",
        )
        .all()
    )
    return any(is_office_active(db, user.office_id) for user in accountants)


async def forward_savings_online_payment_to_district(
    db: Session,
    application_code: str,
    accountant: User,
) -> SavingsCashApplicationOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    if not branch.district_id:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Your branch has no district office assigned",
        )
    if not _active_district_accountant_exists(db, branch.district_id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "No active District Accountant is assigned to this district",
        )
    application = _locked_online_application(
        db,
        application_code,
        branch_id=branch.id,
    )
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) not in {
        "online_accountant_pending",
        "online_accountant_after_district",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online Savings application cannot be forwarded for District verification",
        )
    _save_review(
        db,
        SavingsCashApplicationReview(
            application_id=application.id,
            stage="district_forward",
            decision="forwarded_to_district",
            reviewed_by_user_id=accountant.id,
            reviewed_at=datetime.utcnow(),
            note=None,
        ),
    )
    db.refresh(application)
    return await _application_out(db, application, _review_rows(db, application.id))


async def review_savings_online_payment_as_district_accountant(
    db: Session,
    application_code: str,
    decision: SavingsOnlinePaymentDecision,
    district_accountant: User,
) -> SavingsCashApplicationOut:
    district = _district_for_staff(db, district_accountant)
    application = _locked_online_application(
        db,
        application_code,
        district_id=district.id,
    )
    reviews = _review_rows(db, application.id)
    if _workflow_stage(application, reviews) != "district_accountant_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Online Savings application is not awaiting District Accountant verification",
        )
    if application.submitted_by == district_accountant.id:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "The staff member who submitted the application cannot verify its payment",
        )
    if decision.status == "credited":
        try:
            lock_cost_centre_for_branch(db, application.branch_office_id)
        except HTTPException:
            db.rollback()
            raise
    _save_review(
        db,
        SavingsCashApplicationReview(
            application_id=application.id,
            stage="district_accountant",
            decision=decision.status,
            reviewed_by_user_id=district_accountant.id,
            reviewed_at=datetime.utcnow(),
            note=decision.note.strip() if decision.note else None,
        ),
    )
    db.refresh(application)
    return await _application_out(db, application, _review_rows(db, application.id))


async def forward_savings_online_payment_to_manager(
    db: Session,
    application_code: str,
    accountant: User,
) -> SavingsCashApplicationOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    application = _locked_online_application(
        db,
        application_code,
        branch_id=branch.id,
    )
    reviews = _review_rows(db, application.id)
    stage = _workflow_stage(application, reviews)
    if stage not in {
        "online_accountant_forward_manager",
        "online_accountant_after_district",
    }:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only credited online Savings applications can be forwarded to the Branch Manager",
        )
    credit_review = next(
        (
            review
            for review in reversed(reviews)
            if review.stage in {"online_accountant", "district_accountant"}
            and review.decision == "credited"
        ),
        None,
    )
    if not credit_review or (
        stage == "online_accountant_after_district"
        and reviews[-1].decision != "credited"
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Payment must be marked credited before forwarding to the Branch Manager",
        )
    _save_review(
        db,
        SavingsCashApplicationReview(
            application_id=application.id,
            stage="branch_manager_forward",
            decision="forwarded_to_manager",
            reviewed_by_user_id=accountant.id,
            reviewed_at=datetime.utcnow(),
            note=None,
        ),
    )
    db.refresh(application)
    return await _application_out(db, application, _review_rows(db, application.id))


async def review_savings_cash_receipt(
    db: Session,
    application_code: str,
    decision: SavingsCashReviewDecision,
    cashier: User,
) -> SavingsCashApplicationOut:
    branch = _branch_for_staff(db, cashier, "CASHIER")
    application = _locked_application(db, application_code, branch.id)
    reviews = _review_rows(db, application.id)
    _require_stage(application, reviews, "cashier_pending")
    if decision.status == "received":
        try:
            lock_cost_centre_for_branch(db, branch.id)
        except HTTPException:
            db.rollback()
            raise

    review = SavingsCashApplicationReview(
        application_id=application.id,
        stage="cashier",
        decision=decision.status,
        reviewed_by_user_id=cashier.id,
        reviewed_at=datetime.utcnow(),
        note=decision.note.strip() if decision.note else None,
    )
    _save_review(db, review)
    db.refresh(application)
    return await _application_out(db, application, _review_rows(db, application.id))


async def review_savings_cash_as_accountant(
    db: Session,
    application_code: str,
    decision: SavingsCashAccountantDecision,
    accountant: User,
) -> SavingsCashApplicationOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    application = _locked_application(db, application_code, branch.id)
    reviews = _review_rows(db, application.id)
    _require_stage(application, reviews, "accountant_pending")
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
        SavingsCashApplicationReview(
            application_id=application.id,
            stage="accountant",
            decision=decision.status,
            reviewed_by_user_id=accountant.id,
            reviewed_at=datetime.utcnow(),
            note=decision.note.strip() if decision.note else None,
        ),
    )
    db.refresh(application)
    return await _application_out(db, application, _review_rows(db, application.id))


def _luhn_check_digit(number: str) -> str:
    total = 0
    double_digit = True
    for character in reversed(number):
        value = int(character)
        if double_digit:
            value *= 2
            if value > 9:
                value -= 9
        total += value
        double_digit = not double_digit
    return str((-total) % 10)


def _generate_savings_account_number(
    db: Session,
    branch_id: int,
) -> str:
    branch = (
        db.query(Office)
        .filter(Office.id == branch_id)
        .with_for_update()
        .first()
    )
    district = db.get(Office, branch.district_id) if branch and branch.district_id else None
    if (
        not branch
        or branch.office_type != "branch"
        or not branch.account_number_code
        or not district
        or district.office_type != "district"
        or not district.account_number_code
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Branch and district account-number codes must be configured",
        )
    if (
        len(branch.account_number_code) != 3
        or not branch.account_number_code.isdigit()
        or len(district.account_number_code) != 3
        or not district.account_number_code.isdigit()
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Branch or district account-number code is invalid",
        )

    product_code = (
        db.query(AccountProductCode)
        .filter(AccountProductCode.product_type == "savings")
        .first()
    )
    if not product_code or len(product_code.bank_code) != 2 or not product_code.bank_code.isdigit():
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Savings product bank code is not configured correctly",
        )

    counter = (
        db.query(AccountNumberCounter)
        .filter(
            AccountNumberCounter.product_type == "savings",
            AccountNumberCounter.branch_office_id == branch.id,
        )
        .with_for_update()
        .first()
    )
    if counter is None:
        serial = 1
        counter = AccountNumberCounter(
            product_type="savings",
            branch_office_id=branch.id,
            next_serial=2,
        )
        db.add(counter)
    else:
        serial = counter.next_serial
        if serial > 9_999_999:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Savings account-number serial range is exhausted for this branch",
            )
        counter.next_serial += 1

    body = (
        product_code.bank_code
        + district.account_number_code
        + branch.account_number_code
        + f"{serial:07d}"
    )
    return body + _luhn_check_digit(body)


def _save_manager_decision(
    db: Session,
    application: SavingsAccountApplication,
    manager: User,
    decision: SavingsCashManagerDecision,
    reviews: list[SavingsCashApplicationReview],
) -> None:
    application_id = application.id
    application_code = application.application_code
    review = SavingsCashApplicationReview(
        application_id=application.id,
        stage="manager",
        decision=decision.status,
        reviewed_by_user_id=manager.id,
        reviewed_at=datetime.utcnow(),
        note=decision.note.strip() if decision.note else None,
    )

    if decision.status == "rejected":
        application.application_status = "rejected"
    else:
        if application.payment_method == "cash":
            funds_verified_by = next(
                (
                    item.reviewed_by_user_id
                    for item in reversed(reviews)
                    if item.stage == "cashier" and item.decision == "received"
                ),
                None,
            )
            if not funds_verified_by:
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "Cash receipt verification is missing",
                )
        elif application.payment_method == "online":
            funds_verified_by = next(
                (
                    item.reviewed_by_user_id
                    for item in reversed(reviews)
                    if item.stage in {"online_accountant", "district_accountant"}
                    and item.decision == "credited"
                ),
                None,
            )
            if (
                not funds_verified_by
                or not any(
                    item.stage == "branch_manager_forward"
                    and item.decision == "forwarded_to_manager"
                    for item in reviews
                )
            ):
                raise HTTPException(
                    status.HTTP_409_CONFLICT,
                    "Verified online payment and Branch Accountant forwarding are required",
                )
        else:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Unsupported Savings payment method",
            )
        existing_account = (
            db.query(SavingsAccount)
            .filter(SavingsAccount.application_id == application_id)
            .first()
        )
        existing_deposit = (
            db.query(SavingsAccountTransaction)
            .filter(SavingsAccountTransaction.application_id == application_id)
            .first()
        )
        if existing_account or existing_deposit:
            logger.error(
                "Refusing duplicate Savings approval application_code=%s "
                "application_id=%s account_id=%s transaction_id=%s",
                application_code,
                application_id,
                existing_account.id if existing_account else None,
                existing_deposit.id if existing_deposit else None,
            )
            if existing_account and existing_deposit:
                detail = (
                    "Savings account and opening deposit already exist for this "
                    "application. Refresh and check its status; contact an "
                    "administrator if it remains pending."
                )
            elif existing_deposit:
                detail = (
                    "An opening deposit already exists for this application. "
                    "Refresh and contact an administrator if it remains pending."
                )
            else:
                detail = (
                    "A Savings account already exists without its opening deposit. "
                    "Do not retry; contact an administrator."
                )
            raise HTTPException(status.HTTP_409_CONFLICT, detail)
        account_number = _generate_savings_account_number(
            db,
            application.branch_office_id,
        )
        account = SavingsAccount(
            account_number=account_number,
            application_id=application.id,
            member_application_id=application.member_application_id,
            scheme_id=application.scheme_id,
            branch_office_id=application.branch_office_id,
            balance=application.deposit_amount,
            opened_by_user_id=manager.id,
            opened_at=review.reviewed_at,
        )
        db.add(account)
        try:
            db.flush()
        except IntegrityError as exc:
            db.rollback()
            constraint_name = getattr(
                getattr(exc.orig, "diag", None),
                "constraint_name",
                None,
            )
            logger.exception(
                "Integrity error creating Savings account application_code=%s "
                "application_id=%s constraint=%s",
                application_code,
                application_id,
                constraint_name,
            )
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Could not create the Savings account because an account-number "
                "or application conflict occurred. Check server logs before retrying.",
            ) from exc
        except SQLAlchemyError as exc:
            db.rollback()
            logger.exception("Could not create approved Savings account")
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Could not create approved Savings account",
            ) from exc
        db.add(
            SavingsAccountTransaction(
                account_id=account.id,
                application_id=application.id,
                transaction_type="opening_deposit",
                amount=application.deposit_amount,
                balance_after=application.deposit_amount,
                cash_received_by_user_id=(
                    funds_verified_by
                    if application.payment_method == "cash"
                    else None
                ),
                funds_verified_by_user_id=funds_verified_by,
                recorded_by_user_id=manager.id,
                created_at=review.reviewed_at,
            )
        )
        application.application_status = "approved"

    db.add(review)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        constraint_name = getattr(
            getattr(exc.orig, "diag", None),
            "constraint_name",
            None,
        )
        logger.exception(
            "Integrity error finalizing Savings application_code=%s "
            "application_id=%s constraint=%s",
            application_code,
            application_id,
            constraint_name,
        )
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "The database rejected the Savings account or opening-deposit records. "
            "Refresh and check the application/account status before retrying; "
            "contact an administrator if it remains pending.",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not finalize Savings cash application")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not finalize Savings cash application",
        ) from exc


async def decide_savings_cash_application(
    db: Session,
    application_code: str,
    decision: SavingsCashManagerDecision,
    manager: User,
) -> SavingsCashApplicationOut:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    application = (
        db.query(SavingsAccountApplication)
        .filter(
            SavingsAccountApplication.application_code == application_code,
            SavingsAccountApplication.branch_office_id == branch.id,
            SavingsAccountApplication.payment_method.in_(("cash", "online")),
        )
        .with_for_update()
        .first()
    )
    if not application:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Savings application not found in your branch",
        )
    if application.application_status != "pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Savings application has already reached a final decision",
        )
    reviews = _review_rows(db, application.id)
    expected_stage = (
        "online_manager_pending"
        if application.payment_method == "online"
        else "manager_pending"
    )
    _require_stage(application, reviews, expected_stage)
    _save_manager_decision(db, application, manager, decision, reviews)
    db.refresh(application)
    return await _application_out(db, application, _review_rows(db, application.id))


def _member_review_history(
    db: Session,
    application: MemberApplication,
    actor_cache: dict[int, SavingsCashActorOut],
) -> list[SavingsCashReviewOut]:
    steps: list[SavingsCashReviewOut] = []

    def add_step(
        stage: str,
        decision: str,
        user_id: int | None,
        reviewed_at: datetime | None,
        note: str | None = None,
    ) -> None:
        if user_id is None or reviewed_at is None:
            return
        actor = _actor_out(db, user_id, actor_cache)
        if actor is not None:
            steps.append(
                SavingsCashReviewOut(
                    stage=stage,
                    decision=decision,
                    reviewed_by=actor,
                    reviewed_at=reviewed_at,
                    note=note,
                )
            )

    cashier_decision = (
        "received" if application.cash_received_by_user_id is not None else "not_received"
    )
    add_step(
        "cashier",
        cashier_decision,
        application.cashier_reviewed_by_user_id,
        application.cashier_reviewed_at,
        application.cashier_review_note,
    )
    payment_actor = _actor_out(db, application.payment_reviewed_by, actor_cache)
    if payment_actor and application.payment_reviewed_at:
        if application.payment_method == "cash":
            payment_decision = (
                "approved"
                if application.payment_status == "cash_approved"
                else "not_approved"
            )
        else:
            payment_decision = application.payment_status
        steps.append(
            SavingsCashReviewOut(
                stage=payment_actor.role_code.lower(),
                decision=payment_decision,
                reviewed_by=payment_actor,
                reviewed_at=application.payment_reviewed_at,
                note=application.payment_review_note,
            )
        )
    add_step(
        "district_forward",
        "forwarded",
        application.district_forwarded_by_user_id,
        application.district_forwarded_at,
    )
    add_step(
        "district_accountant",
        application.payment_status,
        application.district_verified_by_user_id,
        application.district_verified_at,
        application.district_verification_note,
    )
    add_step(
        "branch_manager_forward",
        "forwarded",
        application.branch_forwarded_to_manager_by_user_id,
        application.branch_forwarded_to_manager_at,
    )
    add_step(
        "branch_manager",
        application.application_status,
        application.approved_by,
        application.approved_at,
        application.rejection_reason,
    )
    return sorted(steps, key=lambda step: step.reviewed_at)


def _member_history_stage(application: MemberApplication) -> str:
    if application.application_status in {"approved", "rejected"}:
        return application.application_status
    if application.payment_status in {"cash_pending_cashier", "cash_not_received"}:
        return "cashier_pending"
    if application.payment_status == "cash_received":
        return "accountant_pending"
    if application.application_status == "approval_pending":
        return "manager_pending"
    return application.payment_status


def _member_history_out(
    db: Session,
    application: MemberApplication,
    actor_cache: dict[int, SavingsCashActorOut],
    activity_at: datetime,
) -> CashWorkflowHistoryOut:
    submitted_by = _actor_out(db, application.submitted_by, actor_cache)
    branch = db.get(Office, application.branch_office_id)
    if not branch:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Member history references a missing branch",
        )
    return CashWorkflowHistoryOut(
        application_type="member_registration",
        application_code=application.application_code,
        branch_code=branch.code,
        branch_name=branch.name,
        activity_at=activity_at,
        member_code=application.member_code,
        member_name=application.full_name,
        payment_method=application.payment_method,
        amount=application.membership_fee,
        amount_type="membership_fee",
        payment_status=application.payment_status,
        application_status=application.application_status,
        workflow_stage=_member_history_stage(application),
        submitted_by=submitted_by,
        workflow_audit=_member_review_history(db, application, actor_cache),
        created_at=application.created_at,
    )


def history_date_bounds(
    from_date: date | None,
    to_date: date | None,
    all_dates: bool = False,
) -> tuple[datetime | None, datetime | None]:
    if all_dates:
        if from_date is not None or to_date is not None:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "all_dates cannot be combined with from_date or to_date",
            )
        return None, None
    if from_date is None and to_date is None:
        from_date = to_date = datetime.now(_BUSINESS_TIMEZONE).date()
    elif from_date is None or to_date is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Provide both from_date and to_date",
        )
    if from_date > to_date:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "from_date must be on or before to_date",
        )
    try:
        start = datetime.combine(
            from_date,
            time.min,
            tzinfo=_BUSINESS_TIMEZONE,
        ).astimezone(timezone.utc)
        end = datetime.combine(
            to_date + timedelta(days=1),
            time.min,
            tzinfo=_BUSINESS_TIMEZONE,
        ).astimezone(timezone.utc)
    except OverflowError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Date range is outside the supported range",
        ) from exc
    return start.replace(tzinfo=None), end.replace(tzinfo=None)


def _workflow_history_records(
    db: Session,
    member_applications: list[MemberApplication],
    savings_applications: list[SavingsAccountApplication],
    activity_at_by_key: dict[tuple[str, int], datetime],
    limit: int = 100,
    offset: int = 0,
) -> list[CashWorkflowHistoryOut]:
    actor_cache: dict[int, SavingsCashActorOut] = {}
    history = [
        _member_history_out(
            db,
            application,
            actor_cache,
            activity_at_by_key[("member_registration", application.id)],
        )
        for application in member_applications
    ]
    savings_ids = [application.id for application in savings_applications]
    reviews = (
        db.query(SavingsCashApplicationReview)
        .filter(SavingsCashApplicationReview.application_id.in_(savings_ids))
        .order_by(SavingsCashApplicationReview.id)
        .all()
        if savings_ids
        else []
    )
    reviews_by_application: dict[int, list[SavingsCashApplicationReview]] = {}
    for review in reviews:
        reviews_by_application.setdefault(review.application_id, []).append(review)

    for application in savings_applications:
        member = db.get(MemberApplication, application.member_application_id)
        branch = db.get(Office, application.branch_office_id)
        account = (
            db.query(SavingsAccount)
            .filter(SavingsAccount.application_id == application.id)
            .first()
        )
        transaction = (
            db.query(SavingsAccountTransaction)
            .filter(SavingsAccountTransaction.application_id == application.id)
            .first()
        )
        if not member:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings history references a missing member application",
            )
        if not branch:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings history references a missing branch",
            )
        if account and not transaction:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings account is missing its opening-deposit ledger entry",
            )
        history.append(
            CashWorkflowHistoryOut(
                application_type="savings",
                application_code=application.application_code,
                branch_code=branch.code,
                branch_name=branch.name,
                activity_at=activity_at_by_key[("savings", application.id)],
                member_code=member.member_code,
                member_name=member.full_name,
                payment_method=application.payment_method or "cash",
                amount=application.deposit_amount,
                amount_type="opening_deposit",
                payment_status=_savings_payment_status(
                    application,
                    reviews_by_application.get(application.id, []),
                    account is not None,
                ),
                application_status=application.application_status,
                workflow_stage=_workflow_stage(
                    application,
                    reviews_by_application.get(application.id, []),
                ),
                submitted_by=_actor_out(db, application.submitted_by, actor_cache),
                workflow_audit=_reviews_out(
                    db,
                    reviews_by_application.get(application.id, []),
                    actor_cache,
                ),
                account_number=account.account_number if account else None,
                account_balance=account.balance if account else None,
                credited_amount=transaction.amount if transaction else None,
                account_credit_status=(
                    "credited" if transaction else "not_credited"
                ),
                created_at=application.created_at,
            )
        )

    history.sort(key=lambda item: item.activity_at, reverse=True)
    return history[offset : offset + limit]


def _member_action_fields(role_code: str) -> tuple[tuple[str, str], ...]:
    fields = {
        "CASHIER": (
            ("cashier_reviewed_by_user_id", "cashier_reviewed_at"),
        ),
        "BRANCH_ACCOUNTANT": (
            ("payment_reviewed_by", "payment_reviewed_at"),
            ("district_forwarded_by_user_id", "district_forwarded_at"),
            (
                "branch_forwarded_to_manager_by_user_id",
                "branch_forwarded_to_manager_at",
            ),
        ),
        "BRANCH_MANAGER": (("approved_by", "approved_at"),),
        "DISTRICT_ACCOUNTANT": (
            ("district_verified_by_user_id", "district_verified_at"),
        ),
    }
    return fields[role_code]


def _timestamp_in_range(
    value: datetime | None,
    start_at: datetime | None,
    end_at: datetime | None,
) -> bool:
    return value is not None and (
        start_at is None or value >= start_at
    ) and (end_at is None or value < end_at)


def _member_activity_at(
    application: MemberApplication,
    role_code: str,
    user_id: int,
    start_at: datetime | None,
    end_at: datetime | None,
) -> datetime:
    timestamps = [
        getattr(application, timestamp_field)
        for actor_field, timestamp_field in _member_action_fields(role_code)
        if getattr(application, actor_field) == user_id
        and _timestamp_in_range(
            getattr(application, timestamp_field),
            start_at,
            end_at,
        )
    ]
    return max(timestamps)


def list_branch_cash_workflow_history(
    db: Session,
    user: User,
    role_code: str,
    limit: int = 100,
    offset: int = 0,
    from_date: date | None = None,
    to_date: date | None = None,
    all_dates: bool = False,
) -> list[CashWorkflowHistoryOut]:
    branch = _branch_for_staff(db, user, role_code)
    start_at, end_at = history_date_bounds(from_date, to_date, all_dates)
    count = limit + offset

    member_action_conditions = []
    for actor_field, timestamp_field in _member_action_fields(role_code):
        actor_column = getattr(MemberApplication, actor_field)
        timestamp_column = getattr(MemberApplication, timestamp_field)
        conditions = [actor_column == user.id, timestamp_column.isnot(None)]
        if start_at is not None:
            conditions.append(timestamp_column >= start_at)
        if end_at is not None:
            conditions.append(timestamp_column < end_at)
        member_action_conditions.append(and_(*conditions))
    member_query = db.query(MemberApplication).filter(
        MemberApplication.branch_office_id == branch.id,
        or_(*member_action_conditions),
    )

    savings_stages = {
        "CASHIER": ("cashier",),
        "BRANCH_ACCOUNTANT": (
            "accountant",
            "online_accountant",
            "district_forward",
            "branch_manager_forward",
        ),
        "BRANCH_MANAGER": ("manager",),
    }.get(role_code)
    if savings_stages is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Role {role_code} cannot access Savings workflow history",
        )
    savings_review_query = (
        db.query(
            SavingsCashApplicationReview.application_id,
            func.max(SavingsCashApplicationReview.reviewed_at).label("activity_at"),
        )
        .join(
            SavingsAccountApplication,
            SavingsAccountApplication.id
            == SavingsCashApplicationReview.application_id,
        )
        .filter(
            SavingsAccountApplication.branch_office_id == branch.id,
            SavingsCashApplicationReview.reviewed_by_user_id == user.id,
            SavingsCashApplicationReview.stage.in_(savings_stages),
        )
    )
    if role_code == "CASHIER":
        member_query = member_query.filter(MemberApplication.payment_method == "cash")
        savings_review_query = savings_review_query.filter(
            SavingsAccountApplication.payment_method == "cash"
        )
    if start_at is not None:
        savings_review_query = savings_review_query.filter(
            SavingsCashApplicationReview.reviewed_at >= start_at
        )
    if end_at is not None:
        savings_review_query = savings_review_query.filter(
            SavingsCashApplicationReview.reviewed_at < end_at
        )
    savings_activity_at = {
        application_id: activity_at
        for application_id, activity_at in (
            savings_review_query
            .group_by(SavingsCashApplicationReview.application_id)
            .order_by(func.max(SavingsCashApplicationReview.reviewed_at).desc())
            .limit(count)
            .all()
        )
    }

    member_applications = (
        member_query
        .order_by(MemberApplication.updated_at.desc())
        .limit(count)
        .all()
    )
    savings_applications = db.query(SavingsAccountApplication).filter(
        SavingsAccountApplication.id.in_(savings_activity_at)
    ).all() if savings_activity_at else []
    activity_at_by_key = {
        ("member_registration", application.id): _member_activity_at(
            application,
            role_code,
            user.id,
            start_at,
            end_at,
        )
        for application in member_applications
    }
    activity_at_by_key.update(
        {
            ("savings", application_id): activity_at
            for application_id, activity_at in savings_activity_at.items()
        }
    )
    return _workflow_history_records(
        db,
        member_applications,
        savings_applications,
        activity_at_by_key,
        limit,
        offset,
    )


def list_district_cash_workflow_history(
    db: Session,
    district_accountant: User,
    limit: int = 100,
    offset: int = 0,
    from_date: date | None = None,
    to_date: date | None = None,
    branch_code: str | None = None,
    all_dates: bool = False,
) -> list[CashWorkflowHistoryOut]:
    district = _district_for_staff(db, district_accountant)
    start_at, end_at = history_date_bounds(from_date, to_date, all_dates)
    count = limit + offset

    member_action_conditions = []
    for actor_field, timestamp_field in _member_action_fields("DISTRICT_ACCOUNTANT"):
        actor_column = getattr(MemberApplication, actor_field)
        timestamp_column = getattr(MemberApplication, timestamp_field)
        conditions = [actor_column == district_accountant.id, timestamp_column.isnot(None)]
        if start_at is not None:
            conditions.append(timestamp_column >= start_at)
        if end_at is not None:
            conditions.append(timestamp_column < end_at)
        member_action_conditions.append(and_(*conditions))
    member_query = (
        db.query(MemberApplication)
        .join(Office, Office.id == MemberApplication.branch_office_id)
        .filter(
            Office.district_id == district.id,
            Office.office_type == "branch",
            or_(*member_action_conditions),
        )
    )
    savings_review_query = (
        db.query(
            SavingsCashApplicationReview.application_id,
            func.max(SavingsCashApplicationReview.reviewed_at).label("activity_at"),
        )
        .join(
            SavingsAccountApplication,
            SavingsAccountApplication.id
            == SavingsCashApplicationReview.application_id,
        )
        .join(Office, Office.id == SavingsAccountApplication.branch_office_id)
        .filter(
            Office.district_id == district.id,
            Office.office_type == "branch",
            SavingsCashApplicationReview.reviewed_by_user_id == district_accountant.id,
            SavingsCashApplicationReview.stage == "district_accountant",
        )
    )
    if start_at is not None:
        savings_review_query = savings_review_query.filter(
            SavingsCashApplicationReview.reviewed_at >= start_at
        )
    if end_at is not None:
        savings_review_query = savings_review_query.filter(
            SavingsCashApplicationReview.reviewed_at < end_at
        )
    if branch_code is not None:
        normalized_branch_code = branch_code.strip().upper()
        if not normalized_branch_code:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "branch_code cannot be blank",
            )
        member_query = member_query.filter(Office.code == normalized_branch_code)
        savings_review_query = savings_review_query.filter(
            Office.code == normalized_branch_code
        )

    savings_activity_at = {
        application_id: activity_at
        for application_id, activity_at in (
            savings_review_query
            .group_by(SavingsCashApplicationReview.application_id)
            .order_by(func.max(SavingsCashApplicationReview.reviewed_at).desc())
            .limit(count)
            .all()
        )
    }
    member_applications = (
        member_query.order_by(MemberApplication.updated_at.desc())
        .limit(count)
        .all()
    )
    savings_applications = db.query(SavingsAccountApplication).filter(
        SavingsAccountApplication.id.in_(savings_activity_at)
    ).all() if savings_activity_at else []
    activity_at_by_key = {
        ("member_registration", application.id): _member_activity_at(
            application,
            "DISTRICT_ACCOUNTANT",
            district_accountant.id,
            start_at,
            end_at,
        )
        for application in member_applications
    }
    activity_at_by_key.update(
        {
            ("savings", application_id): activity_at
            for application_id, activity_at in savings_activity_at.items()
        }
    )
    return _workflow_history_records(
        db,
        member_applications,
        savings_applications,
        activity_at_by_key,
        limit,
        offset,
    )
