
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.agriculture.agriculture_loan_application import (
    AgricultureLoanApplication,
)
from app.models.agriculture.agriculture_loan_scheme import (
    AgricultureLoanScheme,
)
from app.models.agriculture.agriculture_loan_verification import (
    AgricultureLoanVerification,
)
from app.models.agriculture.agriculture_loan_approval import (
    AgricultureLoanApproval,
)

from app.models.user import User

from app.schemas.agriculture.agriculture_loan_application import (
    AgricultureLoanApplicationResponse,
)
from app.schemas.agriculture.agriculture_loan_approval import (
    AgricultureLoanApprovalCreate,
    AgricultureLoanApprovalResponse,
)


router = APIRouter(
    prefix="/agriculture/loan-approvals",
    tags=["Agriculture - Loan Approval"],
)


APPROVAL_ROLES = [
    "CEO",
    "GM",
    "FINANCE_HEAD",
    "STATE_MANAGER",
    "STATE_ACCOUNTANT",
]


@router.get(
    "/pending",
    response_model=list[AgricultureLoanApplicationResponse],
)
def get_pending_loan_approvals(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVAL_ROLES)),
):
    """
    List applications that have completed verification
    and are waiting for final approval.
    """

    applications = (
        db.query(AgricultureLoanApplication)
        .join(
            AgricultureLoanVerification,
            AgricultureLoanVerification.application_id
            == AgricultureLoanApplication.id,
        )
        .filter(
            AgricultureLoanApplication.status == "UNDER_VERIFICATION",
            AgricultureLoanVerification.decision == "VERIFIED",
        )
        .filter(
            ~db.query(AgricultureLoanApproval.id)
            .filter(
                AgricultureLoanApproval.application_id
                == AgricultureLoanApplication.id
            )
            .exists()
        )
        .order_by(AgricultureLoanApplication.created_at.asc())
        .all()
    )

    return applications


@router.post(
    "/{application_id}/decision",
    response_model=AgricultureLoanApprovalResponse,
    status_code=status.HTTP_201_CREATED,
)
def decide_loan_application(
    application_id: int,
    payload: AgricultureLoanApprovalCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVAL_ROLES)),
):
    """
    Approve or reject an agriculture loan application
    after successful verification.
    """

    application = (
        db.query(AgricultureLoanApplication)
        .filter(
            AgricultureLoanApplication.id == application_id
        )
        .with_for_update()
        .first()
    )

    if not application:
        raise HTTPException(
            status_code=404,
            detail="Agriculture loan application not found.",
        )

    if application.status != "UNDER_VERIFICATION":
        raise HTTPException(
            status_code=400,
            detail=(
                "Only applications with UNDER_VERIFICATION status "
                "can be approved or rejected."
            ),
        )

    # Maker-checker: application creator cannot approve their own application.
    if application.created_by == current_user.id:
        raise HTTPException(
            status_code=403,
            detail="You cannot approve or reject your own loan application.",
        )

    verification = (
        db.query(AgricultureLoanVerification)
        .filter(
            AgricultureLoanVerification.application_id == application_id
        )
        .first()
    )

    if not verification:
        raise HTTPException(
            status_code=400,
            detail="Loan verification has not been completed.",
        )

    if verification.decision != "VERIFIED":
        raise HTTPException(
            status_code=400,
            detail="Only successfully verified applications can be approved.",
        )

    # Maker-checker: verifier cannot approve the same application.
    if verification.verified_by == current_user.id:
        raise HTTPException(
            status_code=403,
            detail="The verifying officer cannot approve the same application.",
        )

    existing_approval = (
        db.query(AgricultureLoanApproval)
        .filter(
            AgricultureLoanApproval.application_id == application_id
        )
        .first()
    )

    if existing_approval:
        raise HTTPException(
            status_code=409,
            detail="A decision has already been recorded for this application.",
        )

    scheme = (
        db.query(AgricultureLoanScheme)
        .filter(
            AgricultureLoanScheme.id == application.scheme_id
        )
        .first()
    )

    if not scheme:
        raise HTTPException(
            status_code=404,
            detail="Loan scheme not found.",
        )

    if payload.decision == "APPROVED":
        approved_amount = payload.approved_amount

        if approved_amount is None:
            raise HTTPException(
                status_code=400,
                detail="Approved amount is required.",
            )

        if approved_amount > application.requested_amount:
            raise HTTPException(
                status_code=400,
                detail="Approved amount cannot exceed the requested amount.",
            )

        if approved_amount < scheme.min_loan_amount:
            raise HTTPException(
                status_code=400,
                detail="Approved amount is below the scheme minimum.",
            )

        if approved_amount > scheme.max_loan_amount:
            raise HTTPException(
                status_code=400,
                detail="Approved amount exceeds the scheme maximum.",
            )

        if (
            verification.recommended_amount is not None
            and approved_amount > verification.recommended_amount
        ):
            raise HTTPException(
                status_code=400,
                detail="Approved amount cannot exceed the verifier's recommended amount.",
            )

        if payload.tenure_months > scheme.tenure_months:
            raise HTTPException(
                status_code=400,
                detail="Approved tenure cannot exceed the scheme tenure.",
            )

    approval = AgricultureLoanApproval(
        application_id=application.id,
        decision=payload.decision,
        approved_amount=(
            payload.approved_amount
            if payload.decision == "APPROVED"
            else None
        ),
        interest_rate=(
            payload.interest_rate
            if payload.decision == "APPROVED"
            else None
        ),
        interest_type=(
            payload.interest_type
            if payload.decision == "APPROVED"
            else None
        ),
        tenure_months=(
            payload.tenure_months
            if payload.decision == "APPROVED"
            else None
        ),
        repayment_frequency=(
            payload.repayment_frequency
            if payload.decision == "APPROVED"
            else None
        ),
        approval_remarks=payload.approval_remarks,
        rejection_reason=payload.rejection_reason,
        approved_by=current_user.id,
    )

    try:
        db.add(approval)

        if payload.decision == "APPROVED":
            application.status = "APPROVED"
        else:
            application.status = "REJECTED"
            application.rejection_reason = payload.rejection_reason

        application.updated_by = current_user.id

        db.commit()
        db.refresh(approval)

        return approval

    except Exception:
        db.rollback()
        raise


@router.get(
    "/application/{application_id}",
    response_model=AgricultureLoanApprovalResponse,
)
def get_loan_approval(
    application_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVAL_ROLES)),
):
    approval = (
        db.query(AgricultureLoanApproval)
        .filter(
            AgricultureLoanApproval.application_id == application_id
        )
        .first()
    )

    if not approval:
        raise HTTPException(
            status_code=404,
            detail="Loan approval record not found.",
        )

    return approval


@router.get(
    "/",
    response_model=list[AgricultureLoanApprovalResponse],
)
def list_loan_approvals(
    decision: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles(*APPROVAL_ROLES)),
):
    query = db.query(AgricultureLoanApproval)

    if decision:
        decision = decision.upper()

        if decision not in ["APPROVED", "REJECTED"]:
            raise HTTPException(
                status_code=400,
                detail="Decision must be APPROVED or REJECTED.",
            )

        query = query.filter(
            AgricultureLoanApproval.decision == decision
        )

    return query.order_by(
        AgricultureLoanApproval.approved_at.desc()
    ).all()
