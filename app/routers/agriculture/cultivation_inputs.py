
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.agriculture.cultivation import AgricultureCultivation
from app.models.agriculture.agriculture_input import AgricultureInput
from app.models.agriculture.cultivation_input import AgricultureCultivationInput

from app.schemas.agriculture.cultivation_input import (
    CultivationInputCreate,
    CultivationInputUpdate,
    CultivationInputStatusUpdate,
    CultivationInputResponse,
)


router = APIRouter(
    prefix="/agriculture/cultivation-inputs",
    tags=["Agriculture - Cultivation Input Management"],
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
            "Input usage can only be recorded for approved cultivation",
        )

    return cultivation


def get_input(db: Session, input_id: int):

    agriculture_input = db.query(AgricultureInput).filter(
        AgricultureInput.id == input_id
    ).first()

    if not agriculture_input:
        raise HTTPException(404, "Agriculture input not found")

    # Supports either is_active or status in the existing master.
    is_active = getattr(agriculture_input, "is_active", None)
    input_status = getattr(agriculture_input, "status", None)

    if is_active is False or (
        input_status is not None
        and str(input_status).upper() != "ACTIVE"
    ):
        raise HTTPException(400, "Selected input is inactive")

    return agriculture_input


def get_record(db: Session, record_id: int):

    record = db.query(AgricultureCultivationInput).filter(
        AgricultureCultivationInput.id == record_id
    ).first()

    if not record:
        raise HTTPException(
            404,
            "Cultivation input record not found",
        )

    return record


def calculate_total(quantity, unit_price):

    return (
        Decimal(str(quantity)) * Decimal(str(unit_price))
    ).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )


# ---------------------------------------------------------
# CREATE
# ---------------------------------------------------------

@router.post(
    "",
    response_model=CultivationInputResponse,
    status_code=201,
    dependencies=[Depends(require_roles(*AGRICULTURE_ROLES))],
)
def create_cultivation_input(
    payload: CultivationInputCreate,
    db: Session = Depends(get_db),
):

    get_cultivation(db, payload.cultivation_id)

    master_input = get_input(db, payload.input_id)

    master_unit = getattr(master_input, "unit", None)

    if master_unit and master_unit.upper() != payload.unit.upper():
        raise HTTPException(
            400,
            f"Unit must match input master unit: {master_unit}",
        )

    total_amount = calculate_total(
        payload.quantity,
        payload.unit_price,
    )

    record = AgricultureCultivationInput(
        cultivation_id=payload.cultivation_id,
        input_id=payload.input_id,
        quantity=payload.quantity,
        unit=payload.unit,
        unit_price=payload.unit_price,
        total_amount=total_amount,
        purchase_date=payload.purchase_date,
        supplier_name=payload.supplier_name,
        bill_number=payload.bill_number,
        remarks=payload.remarks,
        status="PENDING",
    )

    try:
        db.add(record)
        db.commit()
        db.refresh(record)
        return record

    except Exception:
        db.rollback()
        raise HTTPException(
            500,
            "Failed to create cultivation input",
        )


# ---------------------------------------------------------
# LIST / FILTER
# ---------------------------------------------------------

@router.get(
    "",
    response_model=list[CultivationInputResponse],
    dependencies=[Depends(require_roles(*AGRICULTURE_ROLES))],
)
def list_cultivation_inputs(
    cultivation_id: Optional[int] = None,
    input_id: Optional[int] = None,
    status: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
):

    query = db.query(AgricultureCultivationInput)

    if cultivation_id is not None:
        query = query.filter(
            AgricultureCultivationInput.cultivation_id == cultivation_id
        )

    if input_id is not None:
        query = query.filter(
            AgricultureCultivationInput.input_id == input_id
        )

    if status:
        query = query.filter(
            AgricultureCultivationInput.status == status.upper()
        )

    return (
        query.order_by(AgricultureCultivationInput.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


# ---------------------------------------------------------
# CULTIVATION-WISE INPUTS
# ---------------------------------------------------------

@router.get(
    "/cultivation/{cultivation_id}",
    response_model=list[CultivationInputResponse],
    dependencies=[Depends(require_roles(*AGRICULTURE_ROLES))],
)
def get_inputs_by_cultivation(
    cultivation_id: int,
    db: Session = Depends(get_db),
):

    get_cultivation(db, cultivation_id)

    return (
        db.query(AgricultureCultivationInput)
        .filter(
            AgricultureCultivationInput.cultivation_id == cultivation_id
        )
        .order_by(AgricultureCultivationInput.id.desc())
        .all()
    )


# ---------------------------------------------------------
# SINGLE RECORD
# ---------------------------------------------------------

@router.get(
    "/{record_id}",
    response_model=CultivationInputResponse,
    dependencies=[Depends(require_roles(*AGRICULTURE_ROLES))],
)
def get_cultivation_input(
    record_id: int,
    db: Session = Depends(get_db),
):

    return get_record(db, record_id)


# ---------------------------------------------------------
# UPDATE
# ---------------------------------------------------------

@router.put(
    "/{record_id}",
    response_model=CultivationInputResponse,
    dependencies=[Depends(require_roles(*AGRICULTURE_ROLES))],
)
def update_cultivation_input(
    record_id: int,
    payload: CultivationInputUpdate,
    db: Session = Depends(get_db),
):

    record = get_record(db, record_id)

    if record.status != "PENDING":
        raise HTTPException(
            400,
            "Only pending input records can be updated",
        )

    data = payload.model_dump(exclude_unset=True)

    quantity = data.get("quantity", record.quantity)
    unit_price = data.get("unit_price", record.unit_price)
    unit = data.get("unit", record.unit)

    master_input = get_input(db, record.input_id)
    master_unit = getattr(master_input, "unit", None)

    if master_unit and master_unit.upper() != unit.upper():
        raise HTTPException(
            400,
            f"Unit must match input master unit: {master_unit}",
        )

    for field, value in data.items():
        setattr(record, field, value)

    record.total_amount = calculate_total(
        quantity,
        unit_price,
    )

    try:
        db.commit()
        db.refresh(record)
        return record

    except Exception:
        db.rollback()
        raise HTTPException(
            500,
            "Failed to update cultivation input",
        )


# ---------------------------------------------------------
# APPROVE / REJECT
# ---------------------------------------------------------

@router.patch(
    "/{record_id}/status",
    response_model=CultivationInputResponse,
    dependencies=[Depends(require_roles(*AGRICULTURE_ROLES))],
)
def update_cultivation_input_status(
    record_id: int,
    payload: CultivationInputStatusUpdate,
    db: Session = Depends(get_db),
):

    record = get_record(db, record_id)

    if record.status != "PENDING":
        raise HTTPException(
            400,
            "Only pending input records can be approved or rejected",
        )

    record.status = payload.status

    if payload.status == "REJECTED":
        if not payload.rejection_reason or not payload.rejection_reason.strip():
            raise HTTPException(
                400,
                "Rejection reason is required",
            )

        record.rejection_reason = payload.rejection_reason.strip()

    else:
        record.approved_at = datetime.utcnow()
        record.rejection_reason = None

    try:
        db.commit()
        db.refresh(record)
        return record

    except Exception:
        db.rollback()
        raise HTTPException(
            500,
            "Failed to update cultivation input status",
        )
