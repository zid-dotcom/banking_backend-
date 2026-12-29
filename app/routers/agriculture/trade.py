from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.agriculture.trade import (
    AgricultureSupplier,
    AgricultureBuyer,
    AgricultureProcurement,
    AgricultureStock,
    AgricultureSale,
    AgricultureStockMovement,
)

from app.models.agriculture.harvest import AgricultureHarvest
from app.models.agriculture.cultivation import AgricultureCultivation
from app.models.agriculture.agriculture_input import AgricultureInput
from app.models.agriculture.crop import AgricultureCrop

from app.schemas.agriculture.trade import (
    SupplierCreate,
    SupplierResponse,
    BuyerCreate,
    BuyerResponse,
    ProcurementCreate,
    ProcurementResponse,
    SaleCreate,
    SaleResponse,
    StatusUpdate,
)


router = APIRouter(
    prefix="/agriculture/trade",
    tags=["Agriculture - Sales and Procurement"],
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
]

MONEY = Decimal("0.01")


def amount(value):
    return Decimal(value).quantize(MONEY, rounding=ROUND_HALF_UP)


def get_item(db, item_type, item_id):
    if item_type == "CROP":
        item = db.query(AgricultureCrop).filter(
            AgricultureCrop.id == item_id
        ).first()
    else:
        item = db.query(AgricultureInput).filter(
            AgricultureInput.id == item_id
        ).first()

    if not item:
        raise HTTPException(404, f"{item_type} item not found")

    if getattr(item, "status", "ACTIVE") != "ACTIVE":
        raise HTTPException(400, "Selected item is inactive")

    return item


def get_stock(db, stock_id, lock=False):
    query = db.query(AgricultureStock).filter(
        AgricultureStock.id == stock_id
    )

    if lock:
        query = query.with_for_update()

    stock = query.first()

    if not stock:
        raise HTTPException(404, "Stock record not found")

    return stock


def get_procurement(db, procurement_id):
    obj = db.query(AgricultureProcurement).filter(
        AgricultureProcurement.id == procurement_id
    ).first()

    if not obj:
        raise HTTPException(404, "Procurement not found")

    return obj


def get_sale(db, sale_id):
    obj = db.query(AgricultureSale).filter(
        AgricultureSale.id == sale_id
    ).first()

    if not obj:
        raise HTTPException(404, "Sale not found")

    return obj


# ---------------------------------------------------------
# SUPPLIER MASTER
# ---------------------------------------------------------

@router.post(
    "/suppliers",
    response_model=SupplierResponse,
)
def create_supplier(
    payload: SupplierCreate,
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    obj = AgricultureSupplier(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get(
    "/suppliers",
    response_model=list[SupplierResponse],
)
def list_suppliers(
    status: str = Query("ACTIVE"),
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    return db.query(AgricultureSupplier).filter(
        AgricultureSupplier.status == status.upper()
    ).order_by(AgricultureSupplier.id.desc()).all()


# ---------------------------------------------------------
# BUYER MASTER
# ---------------------------------------------------------

@router.post(
    "/buyers",
    response_model=BuyerResponse,
)
def create_buyer(
    payload: BuyerCreate,
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    obj = AgricultureBuyer(**payload.model_dump())
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get(
    "/buyers",
    response_model=list[BuyerResponse],
)
def list_buyers(
    status: str = Query("ACTIVE"),
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    return db.query(AgricultureBuyer).filter(
        AgricultureBuyer.status == status.upper()
    ).order_by(AgricultureBuyer.id.desc()).all()


# ---------------------------------------------------------
# PROCUREMENT
# ---------------------------------------------------------

@router.post(
    "/procurements",
    response_model=ProcurementResponse,
)
def create_procurement(
    payload: ProcurementCreate,
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    data = payload.model_dump()

    if payload.item_type == "CROP":
        harvest = db.query(AgricultureHarvest).filter(
            AgricultureHarvest.id == payload.harvest_id
        ).first()

        if not harvest:
            raise HTTPException(404, "Harvest not found")

        if harvest.status != "APPROVED":
            raise HTTPException(
                400, "Only approved harvest can be procured"
            )

        cultivation = db.query(AgricultureCultivation).filter(
            AgricultureCultivation.id == harvest.cultivation_id
        ).first()

        if not cultivation:
            raise HTTPException(404, "Cultivation not found")

        if cultivation.farmer_id != payload.farmer_id:
            raise HTTPException(
                400, "Farmer does not match the selected harvest"
            )

        if cultivation.crop_id != payload.crop_id:
            raise HTTPException(
                400, "Crop does not match the selected harvest"
            )

        if payload.unit.upper() != harvest.unit.upper():
            raise HTTPException(
                400, "Procurement unit must match harvest unit"
            )

        already_procured = db.query(
            func.coalesce(func.sum(AgricultureProcurement.quantity), 0)
        ).filter(
            AgricultureProcurement.harvest_id == harvest.id,
            AgricultureProcurement.status.in_(["APPROVED", "SUBMITTED"]),
        ).scalar()

        if Decimal(str(already_procured)) + payload.quantity > harvest.marketable_quantity:
            raise HTTPException(
                400,
                "Procurement quantity exceeds remaining marketable harvest quantity"
            )

    else:
        item = get_item(db, "INPUT", payload.input_id)

        if not db.query(AgricultureSupplier).filter(
            AgricultureSupplier.id == payload.supplier_id,
            AgricultureSupplier.status == "ACTIVE",
        ).first():
            raise HTTPException(404, "Active supplier not found")

        if payload.unit.upper() != item.unit.upper():
            raise HTTPException(
                400, "Procurement unit must match input master unit"
            )

    data["unit"] = payload.unit.upper()
    data["total_amount"] = amount(
        payload.quantity * payload.unit_price
    )
    data["status"] = "DRAFT"

    obj = AgricultureProcurement(**data)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


@router.get(
    "/procurements",
    response_model=list[ProcurementResponse],
)
def list_procurements(
    item_type: str | None = None,
    status: str | None = None,
    farmer_id: int | None = None,
    supplier_id: int | None = None,
    skip: int = 0,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    query = db.query(AgricultureProcurement)

    if item_type:
        query = query.filter(
            AgricultureProcurement.item_type == item_type.upper()
        )

    if status:
        query = query.filter(
            AgricultureProcurement.status == status.upper()
        )

    if farmer_id:
        query = query.filter(
            AgricultureProcurement.farmer_id == farmer_id
        )

    if supplier_id:
        query = query.filter(
            AgricultureProcurement.supplier_id == supplier_id
        )

    return query.order_by(
        AgricultureProcurement.id.desc()
    ).offset(skip).limit(limit).all()


@router.get(
    "/procurements/{procurement_id}",
    response_model=ProcurementResponse,
)
def get_procurement_detail(
    procurement_id: int,
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    return get_procurement(db, procurement_id)


@router.patch("/procurements/{procurement_id}/status")
def update_procurement_status(
    procurement_id: int,
    payload: StatusUpdate,
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    try:
        obj = get_procurement(db, procurement_id)

        allowed = {
            "DRAFT": ["SUBMITTED", "CANCELLED"],
            "SUBMITTED": ["APPROVED", "REJECTED", "CANCELLED"],
            "REJECTED": ["SUBMITTED", "CANCELLED"],
            "APPROVED": [],
            "CANCELLED": [],
        }

        if payload.status not in allowed.get(obj.status, []):
            raise HTTPException(
                400,
                f"Cannot change procurement from {obj.status} to {payload.status}"
            )

        if payload.status == "APPROVED":
            item_id = obj.crop_id if obj.item_type == "CROP" else obj.input_id
            item = get_item(db, obj.item_type, item_id)

            if obj.item_type == "CROP":
                harvest = db.query(AgricultureHarvest).filter(
                    AgricultureHarvest.id == obj.harvest_id
                ).with_for_update().first()

                if not harvest or harvest.status != "APPROVED":
                    raise HTTPException(
                        400, "Harvest must remain approved"
                    )

                already_approved = db.query(
                    func.coalesce(
                        func.sum(AgricultureProcurement.quantity), 0
                    )
                ).filter(
                    AgricultureProcurement.harvest_id == obj.harvest_id,
                    AgricultureProcurement.status == "APPROVED",
                    AgricultureProcurement.id != obj.id,
                ).scalar()

                if Decimal(str(already_approved)) + obj.quantity > harvest.marketable_quantity:
                    raise HTTPException(
                        400, "Remaining harvest quantity is insufficient"
                    )

            location = obj.storage_location or "MAIN"

            stock = db.query(AgricultureStock).filter(
                AgricultureStock.item_type == obj.item_type,
                AgricultureStock.item_id == item_id,
                AgricultureStock.unit == obj.unit,
                AgricultureStock.storage_location == location,
            ).with_for_update().first()

            if not stock:
                stock = AgricultureStock(
                    item_type=obj.item_type,
                    item_id=item_id,
                    unit=obj.unit,
                    total_quantity=Decimal("0"),
                    available_quantity=Decimal("0"),
                    storage_location=location,
                )
                db.add(stock)
                db.flush()

            stock.total_quantity += obj.quantity
            stock.available_quantity += obj.quantity

            db.add(AgricultureStockMovement(
                stock_id=stock.id,
                movement_type="IN",
                reference_type="PROCUREMENT",
                reference_id=obj.id,
                quantity_in=obj.quantity,
                quantity_out=Decimal("0"),
                balance_quantity=stock.available_quantity,
                remarks=f"Procurement {obj.procurement_code}",
            ))

            obj.approved_at = datetime.utcnow()
            obj.approved_by = getattr(user, "id", None)

        obj.status = payload.status
        obj.rejection_reason = (
            payload.rejection_reason
            if payload.status == "REJECTED"
            else None
        )

        db.commit()
        db.refresh(obj)
        return obj

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(500, "Unable to update procurement status")


# ---------------------------------------------------------
# STOCK
# ---------------------------------------------------------

@router.get("/stock")
def list_stock(
    item_type: str | None = None,
    item_id: int | None = None,
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    query = db.query(AgricultureStock)

    if item_type:
        query = query.filter(
            AgricultureStock.item_type == item_type.upper()
        )

    if item_id:
        query = query.filter(AgricultureStock.item_id == item_id)

    return query.order_by(AgricultureStock.id.desc()).all()


@router.get("/stock/{stock_id}/movements")
def stock_movements(
    stock_id: int,
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    get_stock(db, stock_id)

    return db.query(AgricultureStockMovement).filter(
        AgricultureStockMovement.stock_id == stock_id
    ).order_by(AgricultureStockMovement.id.desc()).all()


# ---------------------------------------------------------
# SALES
# ---------------------------------------------------------

@router.post(
    "/sales",
    response_model=SaleResponse,
)
def create_sale(
    payload: SaleCreate,
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    item = get_item(db, payload.item_type, payload.item_id)

    stock = get_stock(db, payload.stock_id)

    if stock.item_type != payload.item_type:
        raise HTTPException(400, "Stock item type does not match")

    if stock.item_id != payload.item_id:
        raise HTTPException(400, "Stock item does not match sale item")

    if stock.unit.upper() != payload.unit.upper():
        raise HTTPException(400, "Sale unit does not match stock unit")

    if payload.item_type == "CROP":
        if not db.query(AgricultureBuyer).filter(
            AgricultureBuyer.id == payload.buyer_id,
            AgricultureBuyer.status == "ACTIVE",
        ).first():
            raise HTTPException(404, "Active buyer not found")

    else:
        if not db.query(
            __import__(
                "app.models.agriculture.farmer",
                fromlist=["AgricultureFarmer"]
            ).AgricultureFarmer
        ).filter(
            __import__(
                "app.models.agriculture.farmer",
                fromlist=["AgricultureFarmer"]
            ).AgricultureFarmer.id == payload.farmer_id
        ).first():
            raise HTTPException(404, "Farmer not found")

    data = payload.model_dump()

    # Normalize unit
    data["unit"] = payload.unit.upper()

    # Calculate total amount
    data["total_amount"] = amount(
        payload.quantity * payload.unit_price
    )

    # Initial status
    data["status"] = "DRAFT"

    obj = AgricultureSale(**data)

    db.add(obj)
    db.commit()
    db.refresh(obj)

    return obj


@router.get(
    "/sales",
    response_model=list[SaleResponse],
)
def list_sales(
    item_type: str | None = None,
    status: str | None = None,
    farmer_id: int | None = None,
    buyer_id: int | None = None,
    skip: int = 0,
    limit: int = Query(100, ge=1, le=500),
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    query = db.query(AgricultureSale)

    if item_type:
        query = query.filter(
            AgricultureSale.item_type == item_type.upper()
        )

    if status:
        query = query.filter(
            AgricultureSale.status == status.upper()
        )

    if farmer_id:
        query = query.filter(
            AgricultureSale.farmer_id == farmer_id
        )

    if buyer_id:
        query = query.filter(
            AgricultureSale.buyer_id == buyer_id
        )

    return query.order_by(
        AgricultureSale.id.desc()
    ).offset(skip).limit(limit).all()


@router.get(
    "/sales/{sale_id}",
    response_model=SaleResponse,
)
def get_sale_detail(
    sale_id: int,
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    return get_sale(db, sale_id)


@router.patch("/sales/{sale_id}/status")
def update_sale_status(
    sale_id: int,
    payload: StatusUpdate,
    db: Session = Depends(get_db),
    user=Depends(require_roles(*AGRICULTURE_ROLES)),
):
    try:
        obj = get_sale(db, sale_id)

        allowed = {
            "DRAFT": ["SUBMITTED", "CANCELLED"],
            "SUBMITTED": ["APPROVED", "REJECTED", "CANCELLED"],
            "REJECTED": ["SUBMITTED", "CANCELLED"],
            "APPROVED": [],
            "CANCELLED": [],
        }

        if payload.status not in allowed.get(obj.status, []):
            raise HTTPException(
                400,
                f"Cannot change sale from {obj.status} to {payload.status}"
            )

        if payload.status == "APPROVED":
            stock = get_stock(db, obj.stock_id, lock=True)

            if stock.available_quantity < obj.quantity:
                raise HTTPException(
                    400,
                    f"Insufficient stock. Available: {stock.available_quantity}"
                )

            stock.available_quantity -= obj.quantity
            stock.total_quantity -= obj.quantity

            db.add(AgricultureStockMovement(
                stock_id=stock.id,
                movement_type="OUT",
                reference_type="SALE",
                reference_id=obj.id,
                quantity_in=Decimal("0"),
                quantity_out=obj.quantity,
                balance_quantity=stock.available_quantity,
                remarks=f"Sale {obj.sale_code}",
            ))

            obj.approved_at = datetime.utcnow()
            obj.approved_by = getattr(user, "id", None)

        obj.status = payload.status
        obj.rejection_reason = (
            payload.rejection_reason
            if payload.status == "REJECTED"
            else None
        )

        db.commit()
        db.refresh(obj)
        return obj

    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise HTTPException(500, "Unable to update sale status")
