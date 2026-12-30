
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
from app.core.dependencies import get_current_user, require_roles

from app.models.agriculture.agriculture_loan_scheme import (
    AgricultureLoanScheme,
)

from app.schemas.agriculture.agriculture_loan_scheme import (
    AgricultureLoanSchemeCreate,
    AgricultureLoanSchemeUpdate,
    AgricultureLoanSchemeResponse,
)


router = APIRouter(
    prefix="/agriculture/loan-schemes",
    tags=["Agriculture - Loan Schemes"],
)


# Adjust these role codes if your roles table uses different codes.
SCHEME_MANAGEMENT_ROLES = [
    "CEO",
    "GM",
    "FINANCE_HEAD",
    "STATE_MANAGER",
    "STATE_ACCOUNTANT",
    "DISTRICT_MANAGER",
    "DISTRICT_ACCOUNTANT",
]


def generate_scheme_code(db: Session) -> str:
    """
    Generate a unique scheme code.
    Example: AGR-LOAN-A1B2C3D4
    """
    for _ in range(10):
        code = f"AGR-LOAN-{token_hex(4).upper()}"

        exists = (
            db.query(AgricultureLoanScheme.id)
            .filter(AgricultureLoanScheme.scheme_code == code)
            .first()
        )

        if not exists:
            return code

    raise HTTPException(
        status_code=500,
        detail="Unable to generate unique loan scheme code",
    )


@router.post(
    "/",
    response_model=AgricultureLoanSchemeResponse,
    status_code=201,
)
def create_loan_scheme(
    payload: AgricultureLoanSchemeCreate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*SCHEME_MANAGEMENT_ROLES)),
):
    scheme = AgricultureLoanScheme(
        scheme_code=generate_scheme_code(db),
        **payload.model_dump(),
        created_by=current_user.id,
        status="ACTIVE",
    )

    db.add(scheme)

    try:
        db.commit()
        db.refresh(scheme)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to create agriculture loan scheme",
        )

    return scheme


@router.get(
    "/",
    response_model=list[AgricultureLoanSchemeResponse],
)
def list_loan_schemes(
    search: str | None = Query(default=None),
    status: str | None = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    query = db.query(AgricultureLoanScheme)

    if search:
        search_text = f"%{search.strip()}%"
        query = query.filter(
            or_(
                AgricultureLoanScheme.scheme_code.ilike(search_text),
                AgricultureLoanScheme.scheme_name.ilike(search_text),
            )
        )

    if status:
        normalized_status = status.upper()

        if normalized_status not in ("ACTIVE", "INACTIVE"):
            raise HTTPException(
                status_code=400,
                detail="Status must be ACTIVE or INACTIVE",
            )

        query = query.filter(
            AgricultureLoanScheme.status == normalized_status
        )

    return (
        query.order_by(AgricultureLoanScheme.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get(
    "/active",
    response_model=list[AgricultureLoanSchemeResponse],
)
def get_active_loan_schemes(
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    return (
        db.query(AgricultureLoanScheme)
        .filter(AgricultureLoanScheme.status == "ACTIVE")
        .order_by(AgricultureLoanScheme.scheme_name.asc())
        .all()
    )


@router.get(
    "/{scheme_id}",
    response_model=AgricultureLoanSchemeResponse,
)
def get_loan_scheme(
    scheme_id: int,
    db: Session = Depends(get_db),
    current_user=Depends(get_current_user),
):
    scheme = (
        db.query(AgricultureLoanScheme)
        .filter(AgricultureLoanScheme.id == scheme_id)
        .first()
    )

    if not scheme:
        raise HTTPException(
            status_code=404,
            detail="Agriculture loan scheme not found",
        )

    return scheme


@router.put(
    "/{scheme_id}",
    response_model=AgricultureLoanSchemeResponse,
)
def update_loan_scheme(
    scheme_id: int,
    payload: AgricultureLoanSchemeUpdate,
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*SCHEME_MANAGEMENT_ROLES)),
):
    scheme = (
        db.query(AgricultureLoanScheme)
        .filter(AgricultureLoanScheme.id == scheme_id)
        .first()
    )

    if not scheme:
        raise HTTPException(
            status_code=404,
            detail="Agriculture loan scheme not found",
        )

    update_data = payload.model_dump(exclude_unset=True)

    # Validate the final combination, including unchanged database values.
    final_min = update_data.get(
        "min_loan_amount",
        scheme.min_loan_amount,
    )
    final_max = update_data.get(
        "max_loan_amount",
        scheme.max_loan_amount,
    )

    if final_max < final_min:
        raise HTTPException(
            status_code=400,
            detail="Maximum loan amount must be greater than or equal to minimum loan amount",
        )

    final_security = update_data.get(
        "requires_security",
        scheme.requires_security,
    )
    final_security_description = update_data.get(
        "security_description",
        scheme.security_description,
    )

    if final_security and not final_security_description:
        raise HTTPException(
            status_code=400,
            detail="Security description is required when security is mandatory",
        )

    for field, value in update_data.items():
        setattr(scheme, field, value)

    scheme.updated_by = current_user.id

    try:
        db.commit()
        db.refresh(scheme)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update agriculture loan scheme",
        )

    return scheme


@router.patch(
    "/{scheme_id}/status",
    response_model=AgricultureLoanSchemeResponse,
)
def update_loan_scheme_status(
    scheme_id: int,
    status: str = Query(...),
    db: Session = Depends(get_db),
    current_user=Depends(require_roles(*SCHEME_MANAGEMENT_ROLES)),
):
    normalized_status = status.upper()

    if normalized_status not in ("ACTIVE", "INACTIVE"):
        raise HTTPException(
            status_code=400,
            detail="Status must be ACTIVE or INACTIVE",
        )

    scheme = (
        db.query(AgricultureLoanScheme)
        .filter(AgricultureLoanScheme.id == scheme_id)
        .first()
    )

    if not scheme:
        raise HTTPException(
            status_code=404,
            detail="Agriculture loan scheme not found",
        )

    scheme.status = normalized_status
    scheme.updated_by = current_user.id

    try:
        db.commit()
        db.refresh(scheme)
    except Exception:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail="Unable to update loan scheme status",
        )

    return scheme
