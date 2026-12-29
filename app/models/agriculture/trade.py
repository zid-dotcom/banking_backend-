from datetime import datetime
from secrets import token_hex

from sqlalchemy import (
    Column, Integer, String, Date, DateTime, Numeric, Text,
    ForeignKey, CheckConstraint, UniqueConstraint, Index
)

from app.core.database import Base


class AgricultureSupplier(Base):
    __tablename__ = "agriculture_suppliers"

    id = Column(Integer, primary_key=True, index=True)
    supplier_code = Column(
        String(40), unique=True, nullable=False,
        default=lambda: f"SUP-{token_hex(5).upper()}"
    )
    supplier_name = Column(String(150), nullable=False)
    contact_person = Column(String(150))
    phone = Column(String(20))
    email = Column(String(150))
    address = Column(Text)
    status = Column(String(20), default="ACTIVE", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow,
        onupdate=datetime.utcnow, nullable=False
    )


class AgricultureBuyer(Base):
    __tablename__ = "agriculture_buyers"

    id = Column(Integer, primary_key=True, index=True)
    buyer_code = Column(
        String(40), unique=True, nullable=False,
        default=lambda: f"BUY-{token_hex(5).upper()}"
    )
    buyer_name = Column(String(150), nullable=False)
    buyer_type = Column(String(30), default="CUSTOMER", nullable=False)
    contact_person = Column(String(150))
    phone = Column(String(20))
    email = Column(String(150))
    address = Column(Text)
    status = Column(String(20), default="ACTIVE", nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow,
        onupdate=datetime.utcnow, nullable=False
    )


class AgricultureProcurement(Base):
    __tablename__ = "agriculture_procurements"

    __table_args__ = (
        CheckConstraint(
            "item_type IN ('CROP', 'INPUT')",
            name="ck_agri_procurement_item_type"
        ),
        CheckConstraint(
            "quantity > 0",
            name="ck_agri_procurement_quantity"
        ),
        CheckConstraint(
            "unit_price >= 0 AND total_amount >= 0",
            name="ck_agri_procurement_amount"
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', "
            "'REJECTED', 'CANCELLED')",
            name="ck_agri_procurement_status"
        ),
        Index("ix_agri_procurement_type", "item_type"),
        Index("ix_agri_procurement_date", "procurement_date"),
        Index("ix_agri_procurement_status", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    procurement_code = Column(
        String(40), unique=True, nullable=False,
        default=lambda: f"PRC-{token_hex(6).upper()}"
    )

    item_type = Column(String(20), nullable=False)

    # CROP: crop_id + harvest_id + farmer_id
    # INPUT: input_id + supplier_id
    crop_id = Column(
        Integer,
        ForeignKey("agriculture_crops.id", ondelete="RESTRICT")
    )
    input_id = Column(
        Integer,
        ForeignKey("agriculture_inputs.id", ondelete="RESTRICT")
    )
    harvest_id = Column(
        Integer,
        ForeignKey("agriculture_harvests.id", ondelete="RESTRICT")
    )
    farmer_id = Column(
        Integer,
        ForeignKey("agriculture_farmers.id", ondelete="RESTRICT")
    )
    supplier_id = Column(
        Integer,
        ForeignKey("agriculture_suppliers.id", ondelete="RESTRICT")
    )

    procurement_date = Column(Date, nullable=False)
    quantity = Column(Numeric(14, 3), nullable=False)
    unit = Column(String(30), nullable=False)
    unit_price = Column(Numeric(14, 2), nullable=False)
    total_amount = Column(Numeric(14, 2), nullable=False)

    payment_method = Column(String(20), default="CASH")
    payment_status = Column(String(20), default="PENDING")
    transaction_reference = Column(String(150))

    storage_location = Column(String(250))
    remarks = Column(Text)

    status = Column(String(20), default="DRAFT", nullable=False)
    rejection_reason = Column(Text)

    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow,
        onupdate=datetime.utcnow, nullable=False
    )


class AgricultureStock(Base):
    __tablename__ = "agriculture_stock"

    __table_args__ = (
        CheckConstraint(
            "item_type IN ('CROP', 'INPUT')",
            name="ck_agri_stock_item_type"
        ),
        CheckConstraint(
            "available_quantity >= 0",
            name="ck_agri_stock_available"
        ),
        CheckConstraint(
            "total_quantity >= 0",
            name="ck_agri_stock_total"
        ),
        UniqueConstraint(
            "item_type", "item_id", "unit", "storage_location",
            name="uq_agri_stock_item_location"
        ),
        Index("ix_agri_stock_item", "item_type", "item_id"),
    )

    id = Column(Integer, primary_key=True, index=True)
    item_type = Column(String(20), nullable=False)
    item_id = Column(Integer, nullable=False)

    unit = Column(String(30), nullable=False)
    total_quantity = Column(Numeric(14, 3), default=0, nullable=False)
    available_quantity = Column(Numeric(14, 3), default=0, nullable=False)

    storage_location = Column(String(250), nullable=False, default="MAIN")
    updated_at = Column(
        DateTime, default=datetime.utcnow,
        onupdate=datetime.utcnow, nullable=False
    )


class AgricultureSale(Base):
    __tablename__ = "agriculture_sales"

    __table_args__ = (
        CheckConstraint(
            "item_type IN ('CROP', 'INPUT')",
            name="ck_agri_sale_item_type"
        ),
        CheckConstraint(
            "quantity > 0",
            name="ck_agri_sale_quantity"
        ),
        CheckConstraint(
            "unit_price >= 0 AND total_amount >= 0",
            name="ck_agri_sale_amount"
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'APPROVED', "
            "'REJECTED', 'CANCELLED')",
            name="ck_agri_sale_status"
        ),
        Index("ix_agri_sale_type", "item_type"),
        Index("ix_agri_sale_date", "sale_date"),
        Index("ix_agri_sale_status", "status"),
    )

    id = Column(Integer, primary_key=True, index=True)
    sale_code = Column(
        String(40), unique=True, nullable=False,
        default=lambda: f"SAL-{token_hex(6).upper()}"
    )

    item_type = Column(String(20), nullable=False)
    item_id = Column(Integer, nullable=False)

    # CROP sales use buyer_id.
    # INPUT sales use farmer_id.
    buyer_id = Column(
        Integer,
        ForeignKey("agriculture_buyers.id", ondelete="RESTRICT")
    )
    farmer_id = Column(
        Integer,
        ForeignKey("agriculture_farmers.id", ondelete="RESTRICT")
    )

    stock_id = Column(
        Integer,
        ForeignKey("agriculture_stock.id", ondelete="RESTRICT"),
        nullable=False
    )

    sale_date = Column(Date, nullable=False)
    quantity = Column(Numeric(14, 3), nullable=False)
    unit = Column(String(30), nullable=False)
    unit_price = Column(Numeric(14, 2), nullable=False)
    total_amount = Column(Numeric(14, 2), nullable=False)

    payment_method = Column(String(20), default="CASH")
    payment_status = Column(String(20), default="PENDING")
    transaction_reference = Column(String(150))

    remarks = Column(Text)
    status = Column(String(20), default="DRAFT", nullable=False)
    rejection_reason = Column(Text)

    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime)

    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(
        DateTime, default=datetime.utcnow,
        onupdate=datetime.utcnow, nullable=False
    )


class AgricultureStockMovement(Base):
    __tablename__ = "agriculture_stock_movements"

    id = Column(Integer, primary_key=True, index=True)

    stock_id = Column(
        Integer,
        ForeignKey("agriculture_stock.id", ondelete="RESTRICT"),
        nullable=False
    )

    movement_type = Column(String(20), nullable=False)
    reference_type = Column(String(30), nullable=False)
    reference_id = Column(Integer, nullable=False)

    quantity_in = Column(Numeric(14, 3), default=0, nullable=False)
    quantity_out = Column(Numeric(14, 3), default=0, nullable=False)
    balance_quantity = Column(Numeric(14, 3), nullable=False)

    remarks = Column(Text)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)

    __table_args__ = (
        CheckConstraint(
            "quantity_in >= 0 AND quantity_out >= 0",
            name="ck_agri_movement_nonnegative"
        ),
        Index("ix_agri_movement_stock", "stock_id"),
        Index("ix_agri_movement_reference", "reference_type", "reference_id"),
    )
