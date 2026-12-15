import logging
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.employee import Employee
from app.models.investment_enrollment import (
    InvestmentEnrollment,
    InvestmentEnrollmentPayment,
    InvestmentEnrollmentReview,
)
from app.models.investment_scheme import InvestmentScheme
from app.models.member_application import MemberApplication
from app.models.office import Office
from app.models.role import Role
from app.models.user import User
from app.schemas.investment_enrollment import (
    InvestmentEnrollmentAccountantDecision,
    InvestmentEnrollmentCashierDecision,
    InvestmentEnrollmentCreate,
    InvestmentEnrollmentManagerDecision,
    InvestmentEnrollmentPaymentOut,
    InvestmentEnrollmentOut,
)
from app.schemas.savings_cash_workflow import (
    SavingsCashActorOut,
    SavingsCashReviewOut,
)
from app.services.cost_centre_service import lock_cost_centre_for_branch
from app.services.branch_cash_workflow_receipt_service import (
    record_cashier_workflow_payment,
)

logger = logging.getLogger(__name__)


def _branch_for_staff(
    db: Session,
    staff: User,
    expected_role: str | None = None,
) -> Office:
    if expected_role is not None:
        role = db.get(Role, staff.role_id)
        if not role or role.code != expected_role:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Role is not allowed")
    branch = db.get(Office, staff.office_id)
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


def _review_rows(
    db: Session,
    enrollment_id: int,
) -> list[InvestmentEnrollmentReview]:
    return (
        db.query(InvestmentEnrollmentReview)
        .filter(InvestmentEnrollmentReview.enrollment_id == enrollment_id)
        .order_by(InvestmentEnrollmentReview.id)
        .all()
    )


def _workflow_stage(
    enrollment: InvestmentEnrollment,
    reviews: list[InvestmentEnrollmentReview],
) -> str:
    if enrollment.application_status in {"approved", "rejected"}:
        return enrollment.application_status
    if not reviews or reviews[-1].stage == "cashier":
        return (
            "accountant_pending"
            if reviews and reviews[-1].decision == "received"
            else "cashier_pending"
        )
    if reviews[-1].stage == "accountant":
        return (
            "manager_pending"
            if reviews[-1].decision == "approved"
            else "accountant_pending"
        )
    raise HTTPException(
        status.HTTP_500_INTERNAL_SERVER_ERROR,
        "Investment enrollment has an invalid workflow history",
    )


def _actor_out(db: Session, user_id: int) -> SavingsCashActorOut:
    user = db.get(User, user_id)
    if not user:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Investment workflow references a missing staff member",
        )
    role = db.get(Role, user.role_id)
    if not role:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Investment workflow references a staff member without a role",
        )
    employee = db.get(Employee, user.employee_id) if user.employee_id else None
    return SavingsCashActorOut(
        user_id=user.id,
        name=user.full_name,
        username=user.username,
        staff_code=employee.employee_code if employee else user.username,
        role=role.name,
        role_code=role.code,
    )


def _enrollment_out(
    db: Session,
    enrollment: InvestmentEnrollment,
    reviews: list[InvestmentEnrollmentReview],
) -> InvestmentEnrollmentOut:
    member = db.get(MemberApplication, enrollment.member_application_id)
    scheme = db.get(InvestmentScheme, enrollment.scheme_id)
    branch = db.get(Office, enrollment.branch_office_id)
    submitter = db.get(User, enrollment.submitted_by)
    if not member or not member.member_code or not scheme or not branch or not submitter:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Investment enrollment has incomplete related records",
        )
    initial_payment = next(
        (
            review
            for review in reviews
            if review.stage == "cashier" and review.decision == "received"
        ),
        None,
    )
    payments = (
        [
            InvestmentEnrollmentPaymentOut(
                installment_number=1,
                amount=enrollment.installment_amount,
                paid_at=initial_payment.reviewed_at,
                received_by=_actor_out(db, initial_payment.reviewed_by_user_id),
            )
        ]
        if initial_payment
        else []
    )
    additional_payments = (
        db.query(InvestmentEnrollmentPayment)
        .filter(InvestmentEnrollmentPayment.enrollment_id == enrollment.id)
        .order_by(
            InvestmentEnrollmentPayment.received_at,
            InvestmentEnrollmentPayment.id,
        )
        .all()
    )
    for payment in additional_payments:
        payments.append(
            InvestmentEnrollmentPaymentOut(
                installment_number=len(payments) + 1,
                amount=payment.amount,
                paid_at=payment.received_at,
                received_by=_actor_out(db, payment.received_by_user_id),
            )
        )
    return InvestmentEnrollmentOut(
        application_code=enrollment.application_code,
        member_code=member.member_code,
        member_name=member.full_name,
        scheme_code=scheme.code,
        scheme_name=scheme.name,
        scheme_description=scheme.description,
        daily_amount=scheme.daily_amount,
        weekly_amount=scheme.weekly_amount,
        monthly_amount=scheme.monthly_amount,
        term_months=scheme.term_months,
        annual_interest_rate=scheme.annual_interest_rate,
        interest_method=scheme.interest_method,
        early_withdrawal_allowed=scheme.early_withdrawal_allowed,
        early_withdrawal_penalty_percent=scheme.early_withdrawal_penalty_percent,
        payment_frequency=enrollment.payment_frequency,
        installment_amount=enrollment.installment_amount,
        installments_paid=len(payments),
        total_amount_paid=(
            sum((payment.amount for payment in payments), Decimal("0.00"))
        ),
        payments=payments,
        payment_method="cash",
        branch_code=branch.code,
        branch_name=branch.name,
        application_status=enrollment.application_status,
        workflow_stage=_workflow_stage(enrollment, reviews),
        submitted_by=_actor_out(db, submitter.id),
        workflow_audit=[
            SavingsCashReviewOut(
                stage=review.stage,
                decision=review.decision,
                reviewed_by=_actor_out(db, review.reviewed_by_user_id),
                reviewed_at=review.reviewed_at,
                note=review.note,
            )
            for review in reviews
        ],
        created_at=enrollment.created_at,
    )


def _save_review(
    db: Session,
    enrollment: InvestmentEnrollment,
    reviewer: User,
    stage: str,
    decision: str,
    note: str | None,
) -> InvestmentEnrollmentOut:
    db.add(
        InvestmentEnrollmentReview(
            enrollment_id=enrollment.id,
            stage=stage,
            decision=decision,
            reviewed_by_user_id=reviewer.id,
            reviewed_at=datetime.utcnow(),
            note=note.strip() if note and note.strip() else None,
        )
    )
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save investment enrollment review")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save investment enrollment review",
        ) from exc
    db.refresh(enrollment)
    return _enrollment_out(db, enrollment, _review_rows(db, enrollment.id))


def create_investment_enrollment(
    db: Session,
    data: InvestmentEnrollmentCreate,
    staff: User,
) -> InvestmentEnrollmentOut:
    branch = _branch_for_staff(db, staff)
    member_code = data.member_code.strip().upper()
    member = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.member_code == member_code,
            MemberApplication.branch_office_id == branch.id,
            MemberApplication.application_status == "approved",
        )
        .first()
    )
    if member is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Approved member was not found in your branch",
        )

    scheme = (
        db.query(InvestmentScheme)
        .filter(
            InvestmentScheme.code == data.scheme_code.strip().upper(),
            InvestmentScheme.status == "active",
        )
        .first()
    )
    if scheme is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Active investment scheme not found")
    installment_amount = getattr(scheme, f"{data.payment_frequency}_amount")
    enrollment = InvestmentEnrollment(
        application_code=f"INV-ENR-{uuid4().hex.upper()}",
        member_application_id=member.id,
        scheme_id=scheme.id,
        payment_frequency=data.payment_frequency,
        installment_amount=installment_amount,
        payment_method="cash",
        branch_office_id=branch.id,
        submitted_by=staff.id,
        application_status="pending",
    )
    db.add(enrollment)
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not create investment enrollment")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not create investment enrollment",
        ) from exc
    db.refresh(enrollment)
    return _enrollment_out(db, enrollment, [])


def _pending_enrollment(
    db: Session,
    application_code: str,
    branch_id: int,
) -> InvestmentEnrollment:
    enrollment = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.application_code == application_code,
            InvestmentEnrollment.branch_office_id == branch_id,
            InvestmentEnrollment.application_status == "pending",
        )
        .with_for_update()
        .first()
    )
    if not enrollment:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Pending investment enrollment not found in your branch",
        )
    return enrollment


def _list_pending(
    db: Session,
    staff: User,
    expected_role: str,
    actionable_stage: str,
) -> list[InvestmentEnrollmentOut]:
    branch = _branch_for_staff(db, staff, expected_role)
    enrollments = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.branch_office_id == branch.id,
            InvestmentEnrollment.application_status == "pending",
        )
        .order_by(InvestmentEnrollment.created_at, InvestmentEnrollment.id)
        .all()
    )
    results = []
    for enrollment in enrollments:
        reviews = _review_rows(db, enrollment.id)
        if _workflow_stage(enrollment, reviews) == actionable_stage:
            results.append(_enrollment_out(db, enrollment, reviews))
    return results


def list_cashier_pending(
    db: Session,
    cashier: User,
) -> list[InvestmentEnrollmentOut]:
    return _list_pending(db, cashier, "CASHIER", "cashier_pending")


def list_accountant_pending(
    db: Session,
    accountant: User,
) -> list[InvestmentEnrollmentOut]:
    return _list_pending(
        db,
        accountant,
        "BRANCH_ACCOUNTANT",
        "accountant_pending",
    )


def list_manager_pending(
    db: Session,
    manager: User,
) -> list[InvestmentEnrollmentOut]:
    return _list_pending(db, manager, "BRANCH_MANAGER", "manager_pending")


def _list_approved(
    db: Session,
    staff: User,
    expected_role: str,
) -> list[InvestmentEnrollmentOut]:
    branch = _branch_for_staff(db, staff, expected_role)
    enrollments = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.branch_office_id == branch.id,
            InvestmentEnrollment.application_status == "approved",
        )
        .order_by(InvestmentEnrollment.created_at.desc(), InvestmentEnrollment.id.desc())
        .all()
    )
    return [
        _enrollment_out(db, enrollment, _review_rows(db, enrollment.id))
        for enrollment in enrollments
    ]


def list_accountant_approved(
    db: Session,
    accountant: User,
) -> list[InvestmentEnrollmentOut]:
    return _list_approved(db, accountant, "BRANCH_ACCOUNTANT")


def list_manager_approved(
    db: Session,
    manager: User,
) -> list[InvestmentEnrollmentOut]:
    return _list_approved(db, manager, "BRANCH_MANAGER")


def list_collection_agent_approved(
    db: Session,
    agent: User,
) -> list[InvestmentEnrollmentOut]:
    return _list_approved(db, agent, "COLLECTION_AGENT")


def list_my_enrollments(
    db: Session,
    staff: User,
    application_status: str,
    limit: int = 100,
    offset: int = 0,
) -> list[InvestmentEnrollmentOut]:
    _branch_for_staff(db, staff)
    enrollments = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.submitted_by == staff.id,
            InvestmentEnrollment.application_status == application_status,
        )
        .order_by(
            InvestmentEnrollment.created_at.desc(),
            InvestmentEnrollment.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [
        _enrollment_out(db, enrollment, _review_rows(db, enrollment.id))
        for enrollment in enrollments
    ]


def list_member_enrollments(
    db: Session,
    member: MemberApplication,
) -> list[InvestmentEnrollmentOut]:
    enrollments = (
        db.query(InvestmentEnrollment)
        .filter(InvestmentEnrollment.member_application_id == member.id)
        .order_by(
            InvestmentEnrollment.created_at.desc(),
            InvestmentEnrollment.id.desc(),
        )
        .all()
    )
    return [
        _enrollment_out(db, enrollment, _review_rows(db, enrollment.id))
        for enrollment in enrollments
    ]


def record_daily_cash_payment(
    db: Session,
    enrollment_id: int,
    branch_id: int,
    cash_transaction_id: int,
    amount: Decimal,
    cashier: User,
) -> None:
    enrollment = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.id == enrollment_id,
            InvestmentEnrollment.branch_office_id == branch_id,
            InvestmentEnrollment.application_status == "approved",
        )
        .with_for_update()
        .first()
    )
    if enrollment is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Only approved investment enrollments can receive collections",
        )
    db.add(
        InvestmentEnrollmentPayment(
            enrollment_id=enrollment.id,
            branch_cash_transaction_id=cash_transaction_id,
            amount=amount,
            received_by_user_id=cashier.id,
            received_at=datetime.utcnow(),
        )
    )


def review_cash_receipt(
    db: Session,
    application_code: str,
    decision: InvestmentEnrollmentCashierDecision,
    cashier: User,
) -> InvestmentEnrollmentOut:
    branch = _branch_for_staff(db, cashier, "CASHIER")
    enrollment = _pending_enrollment(db, application_code, branch.id)
    reviews = _review_rows(db, enrollment.id)
    if _workflow_stage(enrollment, reviews) != "cashier_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Investment enrollment is not awaiting cashier receipt",
        )
    if decision.status == "received":
        try:
            lock_cost_centre_for_branch(db, branch.id)
        except HTTPException:
            db.rollback()
            raise
        record_cashier_workflow_payment(
            db,
            cashier,
            branch.id,
            "investment_enrollment_payment",
            enrollment.installment_amount,
            enrollment.application_code,
            decision.note,
            investment_enrollment_id=enrollment.id,
        )
    return _save_review(
        db,
        enrollment,
        cashier,
        "cashier",
        decision.status,
        decision.note,
    )


def review_cash_as_accountant(
    db: Session,
    application_code: str,
    decision: InvestmentEnrollmentAccountantDecision,
    accountant: User,
) -> InvestmentEnrollmentOut:
    branch = _branch_for_staff(db, accountant, "BRANCH_ACCOUNTANT")
    enrollment = _pending_enrollment(db, application_code, branch.id)
    reviews = _review_rows(db, enrollment.id)
    if _workflow_stage(enrollment, reviews) != "accountant_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Investment enrollment is not awaiting Branch Accountant review",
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
    return _save_review(
        db,
        enrollment,
        accountant,
        "accountant",
        decision.status,
        decision.note,
    )


def decide_as_manager(
    db: Session,
    application_code: str,
    decision: InvestmentEnrollmentManagerDecision,
    manager: User,
) -> InvestmentEnrollmentOut:
    branch = _branch_for_staff(db, manager, "BRANCH_MANAGER")
    enrollment = _pending_enrollment(db, application_code, branch.id)
    reviews = _review_rows(db, enrollment.id)
    if _workflow_stage(enrollment, reviews) != "manager_pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Investment enrollment is not awaiting Branch Manager approval",
        )
    if decision.status == "rejected":
        enrollment.application_status = "rejected"
        enrollment.rejection_reason = decision.note.strip()
    else:
        accountant_review = next(
            (
                review
                for review in reversed(reviews)
                if review.stage == "accountant"
                and review.decision == "approved"
            ),
            None,
        )
        if accountant_review is None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "Branch Accountant approval is required before manager approval",
            )
        enrollment.application_status = "approved"

    db.add(
        InvestmentEnrollmentReview(
            enrollment_id=enrollment.id,
            stage="manager",
            decision=decision.status,
            reviewed_by_user_id=manager.id,
            reviewed_at=datetime.utcnow(),
            note=decision.note.strip() if decision.note else None,
        )
    )
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save investment enrollment manager decision")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save investment enrollment manager decision",
        ) from exc
    db.refresh(enrollment)
    return _enrollment_out(db, enrollment, _review_rows(db, enrollment.id))
