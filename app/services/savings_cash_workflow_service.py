import logging
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from zoneinfo import ZoneInfo

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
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
    "manager_pending",
    "approved",
    "rejected",
]:
    if application.application_status in {"approved", "rejected"}:
        return application.application_status
    if not reviews:
        return "cashier_pending"

    last_review = reviews[-1]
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
        account_number=account.account_number if account else None,
    )


def _list_stage_applications(
    db: Session,
    user: User,
    role_code: str,
    stage: str,
) -> list[tuple[SavingsAccountApplication, list[SavingsCashApplicationReview]]]:
    branch = _branch_for_staff(db, user, role_code)
    applications = (
        db.query(SavingsAccountApplication)
        .filter(
            SavingsAccountApplication.branch_office_id == branch.id,
            SavingsAccountApplication.application_status == "pending",
            SavingsAccountApplication.payment_method == "cash",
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
) -> list[SavingsCashApplicationOut]:
    pending = _list_stage_applications(db, user, role_code, stage)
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


def _locked_application(
    db: Session,
    application_code: str,
    branch_id: int,
) -> SavingsAccountApplication:
    application = (
        db.query(SavingsAccountApplication)
        .filter(
            SavingsAccountApplication.application_code == application_code,
            SavingsAccountApplication.branch_office_id == branch_id,
            SavingsAccountApplication.payment_method == "cash",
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
    review = SavingsCashApplicationReview(
        application_id=application.id,
        stage="manager",
        decision=decision.status,
        reviewed_by_user_id=manager.id,
        reviewed_at=datetime.utcnow(),
        note=decision.note.strip() if decision.note else None,
    )
    db.add(review)

    if decision.status == "rejected":
        application.application_status = "rejected"
    else:
        cashier_review = next(
            (
                item
                for item in reversed(reviews)
                if item.stage == "cashier" and item.decision == "received"
            ),
            None,
        )
        if not cashier_review:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Cash receipt verification is missing",
            )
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
        db.flush()
        db.add(
            SavingsAccountTransaction(
                account_id=account.id,
                application_id=application.id,
                transaction_type="opening_deposit",
                amount=application.deposit_amount,
                balance_after=application.deposit_amount,
                cash_received_by_user_id=cashier_review.reviewed_by_user_id,
                recorded_by_user_id=manager.id,
                created_at=review.reviewed_at,
            )
        )
        application.application_status = "approved"

    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Savings account or opening deposit already exists; reload and retry",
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
    application = _locked_application(db, application_code, branch.id)
    reviews = _review_rows(db, application.id)
    _require_stage(application, reviews, "manager_pending")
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
) -> CashWorkflowHistoryOut:
    submitted_by = _actor_out(db, application.submitted_by, actor_cache)
    return CashWorkflowHistoryOut(
        application_type="member_registration",
        application_code=application.application_code,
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


def _history_date_bounds(
    from_date: date | None,
    to_date: date | None,
) -> tuple[datetime, datetime]:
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


def list_branch_cash_workflow_history(
    db: Session,
    user: User,
    role_code: str,
    limit: int = 100,
    offset: int = 0,
    from_date: date | None = None,
    to_date: date | None = None,
) -> list[CashWorkflowHistoryOut]:
    branch = _branch_for_staff(db, user, role_code)
    start_at, end_at = _history_date_bounds(from_date, to_date)
    count = limit + offset
    member_applications = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.branch_office_id == branch.id,
            MemberApplication.created_at >= start_at,
            MemberApplication.created_at < end_at,
        )
        .order_by(MemberApplication.created_at.desc())
        .limit(count)
        .all()
    )
    savings_applications = (
        db.query(SavingsAccountApplication)
        .filter(
            SavingsAccountApplication.branch_office_id == branch.id,
            SavingsAccountApplication.payment_method == "cash",
            SavingsAccountApplication.created_at >= start_at,
            SavingsAccountApplication.created_at < end_at,
        )
        .order_by(SavingsAccountApplication.created_at.desc())
        .limit(count)
        .all()
    )

    actor_cache: dict[int, SavingsCashActorOut] = {}
    history = [
        _member_history_out(db, application, actor_cache)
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
        account = (
            db.query(SavingsAccount)
            .filter(SavingsAccount.application_id == application.id)
            .first()
        )
        if not member:
            raise HTTPException(
                status.HTTP_500_INTERNAL_SERVER_ERROR,
                "Savings history references a missing member application",
            )
        history.append(
            CashWorkflowHistoryOut(
                application_type="savings",
                application_code=application.application_code,
                member_code=member.member_code,
                member_name=member.full_name,
                payment_method=application.payment_method or "cash",
                amount=application.deposit_amount,
                amount_type="opening_deposit",
                payment_status=None,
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
                created_at=application.created_at,
            )
        )

    history.sort(key=lambda item: item.created_at, reverse=True)
    return history[offset : offset + limit]
