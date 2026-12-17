from datetime import datetime, timezone
from decimal import Decimal

from app.models.account_application import SavingsAccountApplication
from app.models.investment_enrollment import (
    InvestmentEnrollment,
    InvestmentEnrollmentReview,
)
from app.models.investment_scheme import InvestmentScheme
from app.models.member_application import MemberApplication
from app.models.savings_account import SavingsAccount, SavingsCashApplicationReview
from app.models.savings_scheme import SavingsScheme
from app.models.share import Share
from app.models.share_workflow import ShareWorkflowReview
from app.schemas.branch_accountant_online_transaction_report import (
    BranchAccountantOnlineTransactionOut,
    OnlineTransactionReviewOut,
)

_MONEY_ZERO = Decimal("0.00")


def _utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _credit_status(decision: str | None) -> str:
    if decision == "credited":
        return "credited"
    if decision == "not_credited":
        return "not_credited"
    return "pending"


def _manager_decision(application_status: str) -> str:
    if application_status == "approved":
        return "approved"
    if application_status == "rejected":
        return "rejected"
    return "pending"


def _review_out(
    review,
    actor_names: dict[int, str],
) -> OnlineTransactionReviewOut:
    return OnlineTransactionReviewOut(
        stage=review.stage,
        decision=review.decision,
        reviewed_at=_utc_datetime(review.reviewed_at),
        reviewed_by_name=actor_names.get(
            review.reviewed_by_user_id,
            "Unknown staff",
        ),
        note=review.note,
    )


def build_online_transaction_entries(
    registrations: list[MemberApplication],
    registration_share_by_member: dict[int, Share],
    savings_rows: list[
        tuple[SavingsAccountApplication, MemberApplication, SavingsScheme]
    ],
    savings_reviews: dict[int, list[SavingsCashApplicationReview]],
    savings_accounts: dict[int, SavingsAccount],
    shares_rows: list[tuple[Share, MemberApplication]],
    share_reviews: dict[int, list[ShareWorkflowReview]],
    actor_names: dict[int, str],
    investment_rows: list[
        tuple[InvestmentEnrollment, MemberApplication, InvestmentScheme]
    ],
    investment_reviews: dict[int, list[InvestmentEnrollmentReview]],
) -> list[tuple[BranchAccountantOnlineTransactionOut, str | None]]:
    entries: list[tuple[BranchAccountantOnlineTransactionOut, str | None]] = []
    for application in registrations:
        share = registration_share_by_member.get(application.id)
        registration_share_amount = (
            share.total_amount if share is not None else _MONEY_ZERO
        )
        amount = application.membership_fee + registration_share_amount
        if application.district_verified_at is not None:
            district_decision = (
                "credited" if share and share.district_credited_at else "not_credited"
            )
        else:
            district_decision = None
        if application.payment_reviewed_at is not None:
            if application.district_forwarded_at is not None:
                branch_decision = "credited"
            elif application.payment_status in {"credited", "not_credited"}:
                branch_decision = application.payment_status
            else:
                branch_decision = None
        else:
            branch_decision = None
        latest_decision = (
            district_decision
            if district_decision is not None
            else branch_decision
        )
        audit = []
        if application.payment_reviewed_at and application.payment_reviewed_by:
            audit.append(
                OnlineTransactionReviewOut(
                    stage="branch_accountant",
                    decision=branch_decision or "reviewed",
                    reviewed_at=_utc_datetime(application.payment_reviewed_at),
                    reviewed_by_name=actor_names.get(
                        application.payment_reviewed_by,
                        "Unknown staff",
                    ),
                    note=application.payment_review_note,
                )
            )
        if application.district_verified_at and application.district_verified_by_user_id:
            audit.append(
                OnlineTransactionReviewOut(
                    stage="district_accountant",
                    decision=district_decision or "reviewed",
                    reviewed_at=_utc_datetime(application.district_verified_at),
                    reviewed_by_name=actor_names.get(
                        application.district_verified_by_user_id,
                        "Unknown staff",
                    ),
                    note=application.district_verification_note,
                )
            )
        manager_status = _manager_decision(application.application_status)
        if application.approved_at and application.approved_by:
            audit.append(
                OnlineTransactionReviewOut(
                    stage="branch_manager",
                    decision=manager_status,
                    reviewed_at=_utc_datetime(application.approved_at),
                    reviewed_by_name=actor_names.get(
                        application.approved_by,
                        "Unknown staff",
                    ),
                    note=application.rejection_reason,
                )
            )
        entries.append(
            (
                BranchAccountantOnlineTransactionOut(
                    transaction_type="member_registration",
                    application_code=application.application_code,
                    member_code=application.member_code,
                    member_name=application.full_name,
                    member_phone=application.phone,
                    amount=amount,
                    payment_transaction_id=application.payment_transaction_id,
                    payment_status=application.payment_status,
                    application_status=application.application_status,
                    credit_status=_credit_status(latest_decision),
                    branch_accountant_decision=branch_decision,
                    branch_accountant_decided_at=(
                        _utc_datetime(application.payment_reviewed_at)
                        if application.payment_reviewed_at
                        else None
                    ),
                    district_accountant_decision=district_decision,
                    district_accountant_decided_at=(
                        _utc_datetime(application.district_verified_at)
                        if application.district_verified_at
                        else None
                    ),
                    manager_decision=manager_status,
                    manager_decided_at=(
                        _utc_datetime(application.approved_at)
                        if application.approved_at
                        else None
                    ),
                    submitted_at=_utc_datetime(application.created_at),
                    membership_fee=application.membership_fee,
                    registration_share_amount=registration_share_amount,
                    share_number=share.share_number if share else None,
                    number_of_shares=share.number_of_shares if share else None,
                    workflow_audit=audit,
                ),
                application.payment_proof_key,
            )
        )

    for application, member, scheme in savings_rows:
        reviews = savings_reviews.get(application.id, [])
        online_credit_reviews = [
            review
            for review in reviews
            if review.stage in {"online_accountant", "district_accountant"}
        ]
        latest_credit = online_credit_reviews[-1] if online_credit_reviews else None
        account = savings_accounts.get(application.id)
        credit_decision = (
            "credited"
            if account is not None
            else latest_credit.decision if latest_credit is not None else None
        )
        manager_status = _manager_decision(application.application_status)
        branch_review = next(
            (
                review
                for review in reversed(reviews)
                if review.stage == "online_accountant"
            ),
            None,
        )
        district_review = next(
            (
                review
                for review in reversed(reviews)
                if review.stage == "district_accountant"
            ),
            None,
        )
        manager_review = next(
            (review for review in reversed(reviews) if review.stage == "manager"),
            None,
        )
        entries.append(
            (
                BranchAccountantOnlineTransactionOut(
                    transaction_type="savings_opening",
                    application_code=application.application_code,
                    member_code=member.member_code,
                    member_name=member.full_name,
                    member_phone=member.phone,
                    amount=application.deposit_amount,
                    payment_transaction_id=application.payment_transaction_id,
                    payment_status=(
                        "credited"
                        if account is not None
                        else latest_credit.decision
                        if latest_credit is not None
                        else "pending_verification"
                    ),
                    application_status=application.application_status,
                    credit_status=_credit_status(credit_decision),
                    branch_accountant_decision=(
                        branch_review.decision if branch_review else None
                    ),
                    branch_accountant_decided_at=(
                        _utc_datetime(branch_review.reviewed_at)
                        if branch_review
                        else None
                    ),
                    district_accountant_decision=(
                        district_review.decision if district_review else None
                    ),
                    district_accountant_decided_at=(
                        _utc_datetime(district_review.reviewed_at)
                        if district_review
                        else None
                    ),
                    manager_decision=manager_status,
                    manager_decided_at=(
                        _utc_datetime(manager_review.reviewed_at)
                        if manager_review
                        else None
                    ),
                    submitted_at=_utc_datetime(application.created_at),
                    scheme_code=scheme.code,
                    scheme_name=scheme.name,
                    workflow_audit=[
                        _review_out(review, actor_names) for review in reviews
                    ],
                ),
                application.payment_proof_key,
            )
        )

    for share, member in shares_rows:
        reviews = share_reviews.get(share.id, [])
        online_credit_reviews = [
            review
            for review in reviews
            if review.stage in {"online_accountant", "district_accountant"}
        ]
        latest_credit = online_credit_reviews[-1] if online_credit_reviews else None
        branch_review = next(
            (
                review
                for review in reversed(reviews)
                if review.stage == "online_accountant"
            ),
            None,
        )
        district_review = next(
            (
                review
                for review in reversed(reviews)
                if review.stage == "district_accountant"
            ),
            None,
        )
        manager_status = _manager_decision(share.status.lower())
        entries.append(
            (
                BranchAccountantOnlineTransactionOut(
                    transaction_type="share_purchase",
                    application_code=share.share_number,
                    member_code=member.member_code,
                    member_name=member.full_name,
                    member_phone=member.phone,
                    amount=share.total_amount,
                    payment_transaction_id=share.transaction_id,
                    payment_status=share.status.lower(),
                    application_status=share.status.lower(),
                    credit_status=_credit_status(
                        "credited"
                        if share.status == "APPROVED"
                        else latest_credit.decision if latest_credit else None
                    ),
                    branch_accountant_decision=(
                        branch_review.decision if branch_review else None
                    ),
                    branch_accountant_decided_at=(
                        _utc_datetime(branch_review.reviewed_at)
                        if branch_review
                        else None
                    ),
                    district_accountant_decision=(
                        district_review.decision if district_review else None
                    ),
                    district_accountant_decided_at=(
                        _utc_datetime(district_review.reviewed_at)
                        if district_review
                        else None
                    ),
                    manager_decision=manager_status,
                    manager_decided_at=(
                        _utc_datetime(share.approved_at)
                        if share.approved_at
                        else _utc_datetime(share.rejected_at)
                        if share.rejected_at
                        else None
                    ),
                    submitted_at=_utc_datetime(share.submitted_at),
                    share_number=share.share_number,
                    number_of_shares=share.number_of_shares,
                    workflow_audit=[
                        _review_out(review, actor_names) for review in reviews
                    ],
                ),
                share.payment_proof,
            )
        )

    for enrollment, member, scheme in investment_rows:
        reviews = investment_reviews.get(enrollment.id, [])
        branch_review = next(
            (
                review
                for review in reversed(reviews)
                if review.stage == "online_accountant"
            ),
            None,
        )
        district_review = next(
            (
                review
                for review in reversed(reviews)
                if review.stage == "district_accountant"
            ),
            None,
        )
        latest_credit = next(
            (
                review
                for review in reversed(reviews)
                if review.stage in {"online_accountant", "district_accountant"}
            ),
            None,
        )
        manager_review = next(
            (review for review in reversed(reviews) if review.stage == "manager"),
            None,
        )
        entries.append(
            (
                BranchAccountantOnlineTransactionOut(
                    transaction_type="investment_enrollment",
                    application_code=enrollment.application_code,
                    member_code=member.member_code,
                    member_name=member.full_name,
                    member_phone=member.phone,
                    amount=enrollment.installment_amount,
                    payment_transaction_id=enrollment.payment_transaction_id,
                    payment_status=(
                        latest_credit.decision
                        if latest_credit is not None
                        else "pending_verification"
                    ),
                    application_status=enrollment.application_status,
                    credit_status=_credit_status(
                        latest_credit.decision if latest_credit else None
                    ),
                    branch_accountant_decision=(
                        branch_review.decision if branch_review else None
                    ),
                    branch_accountant_decided_at=(
                        _utc_datetime(branch_review.reviewed_at)
                        if branch_review
                        else None
                    ),
                    district_accountant_decision=(
                        district_review.decision if district_review else None
                    ),
                    district_accountant_decided_at=(
                        _utc_datetime(district_review.reviewed_at)
                        if district_review
                        else None
                    ),
                    manager_decision=_manager_decision(
                        enrollment.application_status
                    ),
                    manager_decided_at=(
                        _utc_datetime(manager_review.reviewed_at)
                        if manager_review
                        else None
                    ),
                    submitted_at=_utc_datetime(enrollment.created_at),
                    scheme_code=scheme.code,
                    scheme_name=scheme.name,
                    workflow_audit=[
                        _review_out(review, actor_names) for review in reviews
                    ],
                ),
                enrollment.payment_proof_key,
            )
        )

    return entries
