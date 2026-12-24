
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.agriculture.cultivation import AgricultureCultivation
from app.models.agriculture.cultivation_expense import AgricultureCultivationExpense

from app.schemas.agriculture.cultivation_expense import (
    CultivationExpenseCreate,
    CultivationExpenseUpdate,
    CultivationExpenseStatusUpdate,
    CultivationExpenseResponse,
)


router = APIRouter(
    prefix="/agriculture/cultivation-expenses",
    tags=["Agriculture - Cultivation Expense Management"],
)


AGRICULTURE_ROLES = [
    "CEO",
    "GM",
    "STATE_MANAGER",
    "STATE_COORDINATOR",
    "DISTRICT_MANAGER",
    "DISTRICT_ACCOUNTANT",
    "FIELD_OFFICER",
    "BRANCH_MANAGER",
    "BRANCH_ACCOUNTANT",
    "AGRICULTURE_OFFICER",
    "FIELD_ASSISTANT",
]


def get_cultivation(db: Session, cultivation_id: int):

    cultivation = db.query(AgricultureCultivation).filter(
        AgricultureCultivation.id == cultivation_id
    ).first()

    if not cultivation:
        raise HTTPException(404, "Cultivation not found")

    if cultivation.status not in ("APPROVED", "COMPLETED"):
        raise HTTPException(
            400,
            "Expenses can only be recorded for approved cultivation",
        )

    return cultivation


def get_expense(db: Session, expense_id: int):

    expense = db.query(AgricultureCultivationExpense).filter(
        AgricultureCultivationExpense.id == expense_id
    ).first()

    if not expense:
        raise HTTPException(
            404,
            "Cultivation expense not found",
        )

    return expense


# ---------------------------------------------------------
# CREATE EXPENSE
# ---------------------------------------------------------

@router.post(
    "",
    response_model=CultivationExpenseResponse,
    status_code=201,
    dependencies=[Depends(require_roles(*AGRICULTURE_ROLES))],
)
def create_cultivation_expense(
    payload: CultivationExpenseCreate,
    db: Session = Depends(get_db),
):

    get_cultivation(db, payload.cultivation_id)

    expense = AgricultureCultivationExpense(
        cultivation_id=payload.cultivation_id,
        expense_type=payload.expense_type,
        expense_date=payload.expense_date,
        description=payload.description,
        quantity=payload.quantity,
        unit=payload.unit,
        amount=payload.amount,
        payment_method=payload.payment_method,
        reference_number=payload.reference_number,
        remarks=payload.remarks,
        status="PENDING",
    )

    try:
        db.add(expense)
        db.commit()
        db.refresh(expense)
        return expense

    except Exception:
        db.rollback()
        raise HTTPException(
            500,
            "Failed to create cultivation expense",
        )


# ---------------------------------------------------------
# LIST / FILTER
# ---------------------------------------------------------

@router.get(
    "",
    response_model=list[CultivationExpenseResponse],
    dependencies=[Depends(require_roles(*AGRICULTURE_ROLES))],
)
def list_cultivation_expenses(
    cultivation_id: Optional[int] = None,
    expense_type: Optional[str] = None,
    status: Optional[str] = None,
    payment_method: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):

    query = db.query(AgricultureCultivationExpense)

    if cultivation_id is not None:
        query = query.filter(
            AgricultureCultivationExpense.cultivation_id == cultivation_id
        )

    if expense_type:
        query = query.filter(
            AgricultureCultivationExpense.expense_type
            == expense_type.upper()
        )

    if status:
        query = query.filter(
            AgricultureCultivationExpense.status == status.upper()
        )

    if payment_method:
        query = query.filter(
            AgricultureCultivationExpense.payment_method
            == payment_method.upper()
        )

    return (
        query.order_by(AgricultureCultivationExpense.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


# ---------------------------------------------------------
# CULTIVATION-WISE EXPENSES
# ---------------------------------------------------------

@router.get(
    "/cultivation/{cultivation_id}",
    response_model=list[CultivationExpenseResponse],
    dependencies=[Depends(require_roles(*AGRICULTURE_ROLES))],
)
def get_expenses_by_cultivation(
    cultivation_id: int,
    db: Session = Depends(get_db),
):

    get_cultivation(db, cultivation_id)

    return (
        db.query(AgricultureCultivationExpense)
        .filter(
            AgricultureCultivationExpense.cultivation_id == cultivation_id
        )
        .order_by(AgricultureCultivationExpense.expense_date.desc())
        .all()
    )


# ---------------------------------------------------------
# GET SINGLE EXPENSE
# ---------------------------------------------------------

@router.get(
    "/{expense_id}",
    response_model=CultivationExpenseResponse,
    dependencies=[Depends(require_roles(*AGRICULTURE_ROLES))],
)
def get_cultivation_expense(
    expense_id: int,
    db: Session = Depends(get_db),
):

    return get_expense(db, expense_id)


# ---------------------------------------------------------
# UPDATE EXPENSE
# ---------------------------------------------------------

@router.put(
    "/{expense_id}",
    response_model=CultivationExpenseResponse,
    dependencies=[Depends(require_roles(*AGRICULTURE_ROLES))],
)
def update_cultivation_expense(
    expense_id: int,
    payload: CultivationExpenseUpdate,
    db: Session = Depends(get_db),
):

    expense = get_expense(db, expense_id)

    if expense.status != "PENDING":
        raise HTTPException(
            400,
            "Only pending expenses can be updated",
        )

    data = payload.model_dump(exclude_unset=True)

    for field, value in data.items():
        setattr(expense, field, value)

    try:
        db.commit()
        db.refresh(expense)
        return expense

    except Exception:
        db.rollback()
        raise HTTPException(
            500,
            "Failed to update cultivation expense",
        )


# ---------------------------------------------------------
# APPROVE / REJECT EXPENSE
# ---------------------------------------------------------

@router.patch(
    "/{expense_id}/status",
    response_model=CultivationExpenseResponse,
    dependencies=[Depends(require_roles(*AGRICULTURE_ROLES))],
)
def update_cultivation_expense_status(
    expense_id: int,
    payload: CultivationExpenseStatusUpdate,
    db: Session = Depends(get_db),
):

    expense = get_expense(db, expense_id)

    if expense.status != "PENDING":
        raise HTTPException(
            400,
            "Only pending expenses can be approved or rejected",
        )

    if (
        payload.status == "REJECTED"
        and (
            not payload.rejection_reason
            or not payload.rejection_reason.strip()
        )
    ):
        raise HTTPException(
            400,
            "Rejection reason is required",
        )

    expense.status = payload.status

    if payload.status == "REJECTED":
        expense.rejection_reason = payload.rejection_reason.strip()

    else:
        expense.approved_at = datetime.utcnow()
        expense.rejection_reason = None

    try:
        db.commit()
        db.refresh(expense)
        return expense

    except Exception:
        db.rollback()
        raise HTTPException(
            500,
            "Failed to update expense status",
        )
