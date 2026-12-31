from datetime import datetime, timezone

from app.models.account_application import FixedDepositAccountApplication
from app.models.deposit_scheme import DepositScheme
from app.models.fixed_deposit_account import FixedDepositAccount
from app.models.fixed_deposit_application_review import (
    FixedDepositApplicationReview,
)
from app.models.member_application import MemberApplication
from app.schemas.branch_accountant_online_transaction_report import (
    BranchAccountantOnlineTransactionOut,
    OnlineTransactionReviewOut,
)


def _utc_datetime(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _decision_status(application_status: str) -> str:
    if application_status == "approved":
        return "approved"
    if application_status == "rejected":
        return "rejected"
    return "pending"


def build_fixed_deposit_online_entries(
    applications: list[
        tuple[
            FixedDepositAccountApplication,
            MemberApplication,
            DepositScheme,
        ]
    ],
    reviews_by_application: dict[int, list[FixedDepositApplicationReview]],
    accounts_by_application: dict[int, FixedDepositAccount],
    actor_names: dict[int, str],
) -> list[tuple[BranchAccountantOnlineTransactionOut, str | None]]:
    entries = []
    for application, member, scheme in applications:
        reviews = reviews_by_application.get(application.id, [])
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
            (
                review
                for review in reversed(reviews)
                if review.stage == "manager"
            ),
            None,
        )
        account = accounts_by_application.get(application.id)
        payment_status = (
            latest_credit.decision
            if latest_credit is not None
            else "pending_clearance"
            if application.payment_method == "cheque"
            and any(
                review.stage == "cashier" and review.decision == "received"
                for review in reviews
            )
            else "credited"
            if account is not None
            else "pending_verification"
        )
        credit_status = (
            "credited"
            if payment_status == "credited"
            else "not_credited"
            if payment_status == "not_credited"
            else "pending"
        )
        entries.append(
            (
                BranchAccountantOnlineTransactionOut(
                    transaction_type="fixed_deposit",
                    payment_method=application.payment_method,
                    application_code=application.application_code,
                    member_code=member.member_code,
                    member_name=member.full_name,
                    member_phone=member.phone,
                    amount=application.deposit_amount,
                    payment_transaction_id=application.payment_transaction_id,
                    payment_status=payment_status,
                    application_status=application.application_status,
                    credit_status=credit_status,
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
                    manager_decision=_decision_status(
                        application.application_status
                    ),
                    manager_decided_at=(
                        _utc_datetime(manager_review.reviewed_at)
                        if manager_review
                        else None
                    ),
                    submitted_at=_utc_datetime(application.created_at),
                    payment_proof_url=None,
                    scheme_code=scheme.code,
                    scheme_name=scheme.name,
                    account_number=account.account_number if account else None,
                    workflow_audit=[
                        OnlineTransactionReviewOut(
                            stage=review.stage,
                            decision=review.decision,
                            reviewed_at=_utc_datetime(review.reviewed_at),
                            reviewed_by_name=actor_names.get(
                                review.reviewed_by_user_id,
                                "Unknown staff",
                            ),
                            note=review.note,
                        )
                        for review in reviews
                    ],
                ),
                application.payment_proof_key,
            )
        )
    return entries
