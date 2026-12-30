from datetime import datetime

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
)
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import (
    get_current_user,
    require_roles,
)

from app.models.agriculture.agriculture_loan_application import (
    AgricultureLoanApplication,
)

from app.schemas.agriculture.agriculture_loan_application import (
    AgricultureLoanApplicationResponse,
)

from app.models.agriculture.agriculture_loan_scheme import (
    AgricultureLoanScheme,
)

from app.models.agriculture.agriculture_loan_verification import (
    AgricultureLoanVerification,
)

from app.schemas.agriculture.agriculture_loan_verification import (
    AgricultureLoanVerificationCreate,
    AgricultureLoanVerificationResponse,
)


router = APIRouter(
    prefix="/agriculture/loan-verifications",
    tags=["Agriculture - Loan Verification"],
)


# Adjust these codes to match your roles table.
LOAN_VERIFICATION_ROLES = [
    "DISTRICT_ACCOUNTANT",
    "DISTRICT_MANAGER",
    "STATE_ACCOUNTANT",
    "STATE_MANAGER",
    "FINANCE_HEAD",
    "GM",
    "CEO",
]


def get_application_or_404(
    db: Session,
    application_id: int,
):
    application = (
        db.query(AgricultureLoanApplication)
        .filter(
            AgricultureLoanApplication.id == application_id
        )
        .first()
    )

    if not application:
        raise HTTPException(
            status_code=404,
            detail="Agriculture loan application not found",
        )

    return application


def get_verification_or_404(
    db: Session,
    application_id: int,
):
    verification = (
        db.query(AgricultureLoanVerification)
        .filter(
            AgricultureLoanVerification.application_id
            == application_id
        )
        .first()
    )

    if not verification:
        raise HTTPException(
            status_code=404,
            detail="Loan verification record not found",
        )

    return verification


# ---------------------------------------------------------
# START VERIFICATION
# ---------------------------------------------------------

@router.patch(
    "/{application_id}/start",
)
def start_loan_verification(
    application_id: int,

    db: Session = Depends(get_db),

    current_user=Depends(
        require_roles(*LOAN_VERIFICATION_ROLES)
    ),
):

    application = get_application_or_404(
        db,
        application_id,
    )

    if application.status != "SUBMITTED":
        raise HTTPException(
            status_code=400,
            detail=(
                "Only submitted applications can enter verification"
            ),
        )

    # Maker-checker: the person who created the application
    # cannot verify their own application.
    if application.created_by == current_user.id:
        raise HTTPException(
            status_code=403,
            detail=(
                "You cannot verify an application created by you"
            ),
        )

    existing = (
        db.query(AgricultureLoanVerification.id)
        .filter(
            AgricultureLoanVerification.application_id
            == application_id
        )
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Verification has already been completed",
        )

    application.status = "UNDER_VERIFICATION"
    application.updated_by = current_user.id

    try:
        db.commit()
        db.refresh(application)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to start loan verification",
        )

    return {
        "message": "Loan verification started successfully",
        "application_id": application.id,
        "application_number": application.application_number,
        "status": application.status,
    }


# ---------------------------------------------------------
# COMPLETE VERIFICATION
# ---------------------------------------------------------

@router.post(
    "/{application_id}/complete",
    response_model=AgricultureLoanVerificationResponse,
    status_code=201,
)
def complete_loan_verification(
    application_id: int,

    payload: AgricultureLoanVerificationCreate,

    db: Session = Depends(get_db),

    current_user=Depends(
        require_roles(*LOAN_VERIFICATION_ROLES)
    ),
):

    application = get_application_or_404(
        db,
        application_id,
    )

    if application.status != "UNDER_VERIFICATION":
        raise HTTPException(
            status_code=400,
            detail=(
                "Application must be under verification "
                "before completing verification"
            ),
        )

    if application.created_by == current_user.id:
        raise HTTPException(
            status_code=403,
            detail=(
                "You cannot verify an application created by you"
            ),
        )

    existing = (
        db.query(AgricultureLoanVerification)
        .filter(
            AgricultureLoanVerification.application_id
            == application_id
        )
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=400,
            detail="Verification has already been completed",
        )

    # Validate recommended amount against the original
    # requested amount and the scheme's maximum.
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
            detail="Associated loan scheme not found",
        )

    if payload.recommended_amount is not None:
        if payload.recommended_amount > application.requested_amount:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Recommended amount cannot exceed requested amount"
                ),
            )

        if payload.recommended_amount > scheme.max_loan_amount:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Recommended amount exceeds scheme maximum"
                ),
            )

        if payload.recommended_amount < scheme.min_loan_amount:
            raise HTTPException(
                status_code=400,
                detail=(
                    "Recommended amount is below scheme minimum"
                ),
            )

    verification_data = payload.model_dump()

    verification = AgricultureLoanVerification(
        application_id=application_id,
        verified_by=current_user.id,
        verified_at=datetime.utcnow(),
        **verification_data,
    )

    if payload.decision == "VERIFIED":
        application.status = "UNDER_VERIFICATION"

    elif payload.decision == "REJECTED":
        application.status = "REJECTED"

    application.updated_by = current_user.id

    db.add(verification)

    try:
        db.commit()
        db.refresh(verification)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to save loan verification",
        )

    return verification

# ---------------------------------------------------------
# LIST PENDING VERIFICATION APPLICATIONS
# ---------------------------------------------------------

@router.get(
    "/pending",
    response_model=list[AgricultureLoanApplicationResponse],
)
def list_pending_loan_verifications(
    skip: int = 0,
    limit: int = 50,

    db: Session = Depends(get_db),

    current_user=Depends(
        require_roles(*LOAN_VERIFICATION_ROLES)
    ),
):

    if skip < 0:
        raise HTTPException(
            status_code=400,
            detail="Skip cannot be negative",
        )

    if limit < 1 or limit > 200:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 200",
        )

    return (
        db.query(AgricultureLoanApplication)
        .filter(
            AgricultureLoanApplication.status.in_(
                ["SUBMITTED", "UNDER_VERIFICATION"]
            )
        )
        .order_by(
            AgricultureLoanApplication.submitted_at.asc()
        )
        .offset(skip)
        .limit(limit)
        .all()
    )

# ---------------------------------------------------------
# GET VERIFICATION BY APPLICATION ID
# ---------------------------------------------------------

@router.get(
    "/application/{application_id}",
    response_model=AgricultureLoanVerificationResponse,
)
def get_loan_verification(
    application_id: int,

    db: Session = Depends(get_db),

    current_user=Depends(get_current_user),
):

    get_application_or_404(
        db,
        application_id,
    )

    return get_verification_or_404(
        db,
        application_id,
    )


# ---------------------------------------------------------
# LIST VERIFICATIONS
# ---------------------------------------------------------

@router.get(
    "/",
    response_model=list[AgricultureLoanVerificationResponse],
)
def list_loan_verifications(
    decision: str | None = None,

    skip: int = 0,

    limit: int = 50,

    db: Session = Depends(get_db),

    current_user=Depends(
        require_roles(*LOAN_VERIFICATION_ROLES)
    ),
):

    if skip < 0:
        raise HTTPException(
            status_code=400,
            detail="Skip cannot be negative",
        )

    if limit < 1 or limit > 200:
        raise HTTPException(
            status_code=400,
            detail="Limit must be between 1 and 200",
        )

    query = db.query(AgricultureLoanVerification)

    if decision:
        normalized_decision = decision.upper()

        if normalized_decision not in (
            "VERIFIED",
            "REJECTED",
        ):
            raise HTTPException(
                status_code=400,
                detail="Decision must be VERIFIED or REJECTED",
            )

        query = query.filter(
            AgricultureLoanVerification.decision
            == normalized_decision
        )

    return (
        query.order_by(
            AgricultureLoanVerification.id.desc()
        )
        .offset(skip)
        .limit(limit)
        .all()
    )