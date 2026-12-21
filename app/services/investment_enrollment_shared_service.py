import logging
from datetime import datetime
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.access import is_office_active
from app.models.account_application import (
    FixedDepositAccountApplication,
    SavingsAccountApplication,
)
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
from app.models.share import Share
from app.models.user import User
from app.schemas.investment_enrollment import (
    InvestmentEnrollmentOut,
    InvestmentEnrollmentPaymentOut,
)
from app.schemas.savings_cash_workflow import (
    SavingsCashActorOut,
    SavingsCashReviewOut,
)
from app.services.object_storage_service import create_private_download_url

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
    if enrollment.payment_method == "online":
        if not reviews or reviews[-1].stage == "submission":
            return "online_accountant_pending"
        latest = reviews[-1]
        if latest.stage == "online_accountant":
            return (
                "online_accountant_forward_manager"
                if latest.decision == "credited"
                else "online_accountant_pending"
            )
        if latest.stage == "district_forward":
            return "district_accountant_pending"
        if latest.stage == "district_accountant":
            return "online_accountant_after_district"
        if latest.stage == "branch_manager_forward":
            return "manager_pending"
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Online investment enrollment has an invalid workflow history",
        )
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
    if enrollment.payment_method == "online":
        initial_payment = next(
            (
                review
                for review in reversed(reviews)
                if review.stage in {"online_accountant", "district_accountant"}
            ),
            None,
        )
        if initial_payment and initial_payment.decision != "credited":
            initial_payment = None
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
        account_number=enrollment.account_number,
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
        payment_method=enrollment.payment_method,
        payment_transaction_id=enrollment.payment_transaction_id,
        payment_proof_url=None,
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


async def _online_enrollment_out(
    db: Session,
    enrollment: InvestmentEnrollment,
    reviews: list[InvestmentEnrollmentReview] | None = None,
) -> InvestmentEnrollmentOut:
    result = _enrollment_out(
        db,
        enrollment,
        reviews if reviews is not None else _review_rows(db, enrollment.id),
    )
    if enrollment.payment_proof_key:
        result.payment_proof_url = await create_private_download_url(
            enrollment.payment_proof_key,
            expires_in=300,
        )
    return result


def _online_transaction_id_is_used(db: Session, value: str) -> bool:
    normalized = value.lower()
    return any(
        db.query(model.id)
        .filter(
            column.is_not(None),
            func.lower(func.trim(column)) == normalized,
        )
        .first()
        is not None
        for model, column in (
            (InvestmentEnrollment, InvestmentEnrollment.payment_transaction_id),
            (MemberApplication, MemberApplication.payment_transaction_id),
            (SavingsAccountApplication, SavingsAccountApplication.payment_transaction_id),
            (FixedDepositAccountApplication, FixedDepositAccountApplication.payment_transaction_id),
            (Share, Share.transaction_id),
        )
    )
