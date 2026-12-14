from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.models.user import User
from app.schemas.investment_enrollment import (
    InvestmentEnrollmentAccountantDecision,
    InvestmentEnrollmentCashierDecision,
    InvestmentEnrollmentCreate,
    InvestmentEnrollmentManagerDecision,
    InvestmentEnrollmentOut,
)
from app.services import investment_enrollment_service

router = APIRouter()


@router.post(
    "/staff/investment-enrollments",
    response_model=InvestmentEnrollmentOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Staff Investment Enrollment APIs"],
    summary="Submit an investment enrollment for cash",
)
def create_investment_enrollment(
    data: InvestmentEnrollmentCreate,
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return investment_enrollment_service.create_investment_enrollment(db, data, staff)


@router.get(
    "/staff/investment-enrollments/my-applications/pending",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Staff Investment Enrollment APIs"],
    summary="List your pending investment enrollments",
)
def list_my_pending_investment_enrollments(
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return investment_enrollment_service.list_my_enrollments(
        db,
        staff,
        "pending",
        limit,
        offset,
    )


@router.get(
    "/staff/investment-enrollments/my-applications/approved",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Staff Investment Enrollment APIs"],
    summary="List your approved investment enrollments",
)
def list_my_approved_investment_enrollments(
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return investment_enrollment_service.list_my_enrollments(
        db,
        staff,
        "approved",
        limit,
        offset,
    )


@router.get(
    "/collection-agent/investment-enrollments/approved",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Collection Agent Investment Collection APIs"],
    summary="List approved investment enrollments in the agent's branch",
)
def list_collection_agent_approved_investment_enrollments(
    db: Session = Depends(get_db),
    agent: User = Depends(require_roles("COLLECTION_AGENT")),
):
    return investment_enrollment_service.list_collection_agent_approved(db, agent)


@router.get(
    "/cashier/investment-enrollments/pending",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Cashier Investment Enrollment APIs"],
)
def list_cashier_pending_investment_enrollments(
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return investment_enrollment_service.list_cashier_pending(db, cashier)


@router.patch(
    "/cashier/investment-enrollments/{application_code}/cash-receipt",
    response_model=InvestmentEnrollmentOut,
    tags=["Cashier Investment Enrollment APIs"],
)
def review_investment_cash_receipt(
    application_code: Annotated[str, Path(min_length=1, max_length=50)],
    data: InvestmentEnrollmentCashierDecision,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return investment_enrollment_service.review_cash_receipt(
        db,
        application_code,
        data,
        cashier,
    )


@router.get(
    "/accountant/investment-enrollments/pending-cash",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Branch Accountant Investment Enrollment APIs"],
)
def list_accountant_pending_investment_enrollments(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return investment_enrollment_service.list_accountant_pending(db, accountant)


@router.get(
    "/accountant/investment-enrollments/approved",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Branch Accountant Investment Enrollment APIs"],
)
def list_accountant_approved_investment_enrollments(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return investment_enrollment_service.list_accountant_approved(
        db,
        accountant,
    )


@router.patch(
    "/accountant/investment-enrollments/{application_code}/cash-approval",
    response_model=InvestmentEnrollmentOut,
    tags=["Branch Accountant Investment Enrollment APIs"],
)
def review_investment_cash_as_accountant(
    application_code: Annotated[str, Path(min_length=1, max_length=50)],
    data: InvestmentEnrollmentAccountantDecision,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return investment_enrollment_service.review_cash_as_accountant(
        db,
        application_code,
        data,
        accountant,
    )


@router.get(
    "/branch-manager/investment-enrollments/pending-approval",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Branch Manager Investment Enrollment APIs"],
)
def list_manager_pending_investment_enrollments(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return investment_enrollment_service.list_manager_pending(db, manager)


@router.get(
    "/branch-manager/investment-enrollments/approved",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Branch Manager Investment Enrollment APIs"],
)
def list_manager_approved_investment_enrollments(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return investment_enrollment_service.list_manager_approved(db, manager)


@router.patch(
    "/branch-manager/investment-enrollments/{application_code}/decision",
    response_model=InvestmentEnrollmentOut,
    tags=["Branch Manager Investment Enrollment APIs"],
)
def decide_investment_enrollment(
    application_code: Annotated[str, Path(min_length=1, max_length=50)],
    data: InvestmentEnrollmentManagerDecision,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return investment_enrollment_service.decide_as_manager(
        db,
        application_code,
        data,
        manager,
    )
