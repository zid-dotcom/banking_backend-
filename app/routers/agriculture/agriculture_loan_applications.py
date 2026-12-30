from datetime import datetime
from secrets import token_hex

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
)
from sqlalchemy.orm import Session
from sqlalchemy import or_

from app.core.database import get_db
from app.core.dependencies import (
    get_current_user,
    require_roles,
)

from app.models.agriculture.agriculture_loan_application import (
    AgricultureLoanApplication,
)

from app.models.agriculture.agriculture_loan_scheme import (
    AgricultureLoanScheme,
)

from app.models.agriculture.farmer import AgricultureFarmer

from app.schemas.agriculture.agriculture_loan_application import (
    AgricultureLoanApplicationCreate,
    AgricultureLoanApplicationUpdate,
    AgricultureLoanApplicationResponse,
)


router = APIRouter(
    prefix="/agriculture/loan-applications",
    tags=["Agriculture - Loan Applications"],
)


# Change these role codes if your roles table uses different codes.
LOAN_APPLICATION_ROLES = [
    "CEO",
    "GM",
    "FINANCE_HEAD",
    "STATE_MANAGER",
    "STATE_ACCOUNTANT",
    "DISTRICT_MANAGER",
    "DISTRICT_ACCOUNTANT",
    "BRANCH_MANAGER",
    "FIELD_OFFICER",
]


def generate_application_number(db: Session) -> str:
    """
    Example:
    AGR-APP-20261230-A1B2C3D4
    """

    for _ in range(10):

        code = (
            f"AGR-APP-{datetime.utcnow().strftime('%Y%m%d')}-"
            f"{token_hex(4).upper()}"
        )

        exists = (
            db.query(AgricultureLoanApplication.id)
            .filter(
                AgricultureLoanApplication.application_number == code
            )
            .first()
        )

        if not exists:
            return code

    raise HTTPException(
        status_code=500,
        detail="Unable to generate application number",
    )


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


# ---------------------------------------------------------
# CREATE APPLICATION
# ---------------------------------------------------------

@router.post(
    "/",
    response_model=AgricultureLoanApplicationResponse,
    status_code=201,
)
def create_loan_application(
    payload: AgricultureLoanApplicationCreate,
    db: Session = Depends(get_db),
    current_user=Depends(
        require_roles(*LOAN_APPLICATION_ROLES)
    ),
):

    # Check farmer exists.
    farmer = (
        db.query(AgricultureFarmer)
        .filter(
            AgricultureFarmer.id == payload.farmer_id
        )
        .first()
    )

    if not farmer:
        raise HTTPException(
            status_code=404,
            detail="Agriculture farmer not found",
        )

    # Check scheme exists and is active.
    scheme = (
        db.query(AgricultureLoanScheme)
        .filter(
            AgricultureLoanScheme.id == payload.scheme_id
        )
        .first()
    )

    if not scheme:
        raise HTTPException(
            status_code=404,
            detail="Agriculture loan scheme not found",
        )

    if scheme.status != "ACTIVE":
        raise HTTPException(
            status_code=400,
            detail="Selected loan scheme is inactive",
        )

    # Validate requested loan amount.
    if payload.requested_amount < scheme.min_loan_amount:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Minimum loan amount for this scheme is "
                f"{scheme.min_loan_amount}"
            ),
        )

    if payload.requested_amount > scheme.max_loan_amount:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Maximum loan amount for this scheme is "
                f"{scheme.max_loan_amount}"
            ),
        )

    # Use scheme tenure if the user does not provide one.
    tenure = (
        payload.tenure_months
        if payload.tenure_months is not None
        else scheme.tenure_months
    )

    if tenure > scheme.tenure_months:
        raise HTTPException(
            status_code=400,
            detail=(
                f"Maximum tenure allowed for this scheme is "
                f"{scheme.tenure_months} months"
            ),
        )

    application = AgricultureLoanApplication(
        application_number=generate_application_number(db),

        farmer_id=payload.farmer_id,
        scheme_id=payload.scheme_id,

        requested_amount=payload.requested_amount,

        interest_rate=scheme.interest_rate,
        interest_type=scheme.interest_type,

        tenure_months=tenure,

        repayment_frequency=scheme.repayment_frequency,

        loan_purpose=payload.loan_purpose,
        agricultural_activity=payload.agricultural_activity,

        expected_income=payload.expected_income,

        existing_loan_details=payload.existing_loan_details,
        remarks=payload.remarks,

        status="DRAFT",

        created_by=current_user.id,
    )

    db.add(application)

    try:
        db.commit()
        db.refresh(application)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to create agriculture loan application",
        )

    return application


# ---------------------------------------------------------
# LIST APPLICATIONS
# ---------------------------------------------------------

@router.get(
    "/",
    response_model=list[AgricultureLoanApplicationResponse],
)
def list_loan_applications(
    search: str | None = Query(default=None),

    farmer_id: int | None = Query(default=None, gt=0),

    scheme_id: int | None = Query(default=None, gt=0),

    status: str | None = Query(default=None),

    skip: int = Query(default=0, ge=0),

    limit: int = Query(default=50, ge=1, le=200),

    db: Session = Depends(get_db),

    current_user=Depends(get_current_user),
):

    query = db.query(AgricultureLoanApplication)

    if search:
        search_text = f"%{search.strip()}%"

        query = query.filter(
            AgricultureLoanApplication.application_number.ilike(
                search_text
            )
        )

    if farmer_id is not None:
        query = query.filter(
            AgricultureLoanApplication.farmer_id == farmer_id
        )

    if scheme_id is not None:
        query = query.filter(
            AgricultureLoanApplication.scheme_id == scheme_id
        )

    if status:
        normalized_status = status.upper()

        allowed_statuses = [
            "DRAFT",
            "SUBMITTED",
            "UNDER_VERIFICATION",
            "APPROVED",
            "REJECTED",
            "CANCELLED",
        ]

        if normalized_status not in allowed_statuses:
            raise HTTPException(
                status_code=400,
                detail="Invalid application status",
            )

        query = query.filter(
            AgricultureLoanApplication.status == normalized_status
        )

    return (
        query.order_by(
            AgricultureLoanApplication.id.desc()
        )
        .offset(skip)
        .limit(limit)
        .all()
    )


# ---------------------------------------------------------
# GET APPLICATION BY ID
# ---------------------------------------------------------

@router.get(
    "/{application_id}",
    response_model=AgricultureLoanApplicationResponse,
)
def get_loan_application(
    application_id: int,

    db: Session = Depends(get_db),

    current_user=Depends(get_current_user),
):

    return get_application_or_404(
        db,
        application_id,
    )


# ---------------------------------------------------------
# UPDATE DRAFT APPLICATION
# ---------------------------------------------------------

@router.put(
    "/{application_id}",
    response_model=AgricultureLoanApplicationResponse,
)
def update_loan_application(
    application_id: int,

    payload: AgricultureLoanApplicationUpdate,

    db: Session = Depends(get_db),

    current_user=Depends(
        require_roles(*LOAN_APPLICATION_ROLES)
    ),
):

    application = get_application_or_404(
        db,
        application_id,
    )

    if application.status != "DRAFT":
        raise HTTPException(
            status_code=400,
            detail="Only draft applications can be updated",
        )

    update_data = payload.model_dump(
        exclude_unset=True
    )

    for field, value in update_data.items():
        setattr(application, field, value)

    application.updated_by = current_user.id

    try:
        db.commit()
        db.refresh(application)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update agriculture loan application",
        )

    return application


# ---------------------------------------------------------
# SUBMIT APPLICATION
# ---------------------------------------------------------

@router.patch(
    "/{application_id}/submit",
    response_model=AgricultureLoanApplicationResponse,
)
def submit_loan_application(
    application_id: int,

    db: Session = Depends(get_db),

    current_user=Depends(
        require_roles(*LOAN_APPLICATION_ROLES)
    ),
):

    application = get_application_or_404(
        db,
        application_id,
    )

    if application.status != "DRAFT":
        raise HTTPException(
            status_code=400,
            detail="Only draft applications can be submitted",
        )

    # Recheck scheme status before submission.
    scheme = (
        db.query(AgricultureLoanScheme)
        .filter(
            AgricultureLoanScheme.id == application.scheme_id
        )
        .first()
    )

    if not scheme or scheme.status != "ACTIVE":
        raise HTTPException(
            status_code=400,
            detail="Loan scheme is no longer active",
        )

    application.status = "SUBMITTED"
    application.submitted_at = datetime.utcnow()
    application.updated_by = current_user.id

    try:
        db.commit()
        db.refresh(application)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to submit agriculture loan application",
        )

    return application


# ---------------------------------------------------------
# CANCEL DRAFT APPLICATION
# ---------------------------------------------------------

@router.patch(
    "/{application_id}/cancel",
    response_model=AgricultureLoanApplicationResponse,
)
def cancel_loan_application(
    application_id: int,

    db: Session = Depends(get_db),

    current_user=Depends(
        require_roles(*LOAN_APPLICATION_ROLES)
    ),
):

    application = get_application_or_404(
        db,
        application_id,
    )

    if application.status != "DRAFT":
        raise HTTPException(
            status_code=400,
            detail="Only draft applications can be cancelled",
        )

    application.status = "CANCELLED"
    application.updated_by = current_user.id

    try:
        db.commit()
        db.refresh(application)

    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to cancel agriculture loan application",
        )

    return application