
from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    Date,
    DateTime,
    Numeric,
    Text,
    ForeignKey,
    CheckConstraint,
    Index,
)

from app.core.database import Base


class AgricultureCultivationInput(Base):
    __tablename__ = "agriculture_cultivation_inputs"

    __table_args__ = (
        CheckConstraint(
            "quantity > 0",
            name="ck_cultivation_input_quantity_positive",
        ),
        CheckConstraint(
            "unit_price >= 0",
            name="ck_cultivation_input_price_nonnegative",
        ),
        CheckConstraint(
            "total_amount >= 0",
            name="ck_cultivation_input_amount_nonnegative",
        ),
        Index(
            "ix_cultivation_input_cultivation_id",
            "cultivation_id",
        ),
        Index(
            "ix_cultivation_input_input_id",
            "input_id",
        ),
        Index(
            "ix_cultivation_input_status",
            "status",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    cultivation_id = Column(
        Integer,
        ForeignKey(
            "agriculture_cultivations.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    input_id = Column(
        Integer,
        ForeignKey(
            "agriculture_inputs.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    quantity = Column(
        Numeric(14, 3),
        nullable=False,
    )

    unit = Column(
        String(30),
        nullable=False,
    )

    unit_price = Column(
        Numeric(14, 2),
        nullable=False,
        default=0,
    )

    total_amount = Column(
        Numeric(14, 2),
        nullable=False,
        default=0,
    )

    purchase_date = Column(
        Date,
        nullable=True,
    )

    supplier_name = Column(
        String(200),
        nullable=True,
    )

    bill_number = Column(
        String(100),
        nullable=True,
    )

    status = Column(
        String(20),
        nullable=False,
        default="PENDING",
    )

    remarks = Column(
        Text,
        nullable=True,
    )

    rejection_reason = Column(
        Text,
        nullable=True,
    )

    created_by = Column(
        Integer,
        nullable=True,
    )

    updated_by = Column(
        Integer,
        nullable=True,
    )

    approved_by = Column(
        Integer,
        nullable=True,
    )

    approved_at = Column(
        DateTime,
        nullable=True,
    )

    created_at = Column(
        DateTime,
        default=datetime.utcnow,
        nullable=False,
    )

    updated_at = Column(
        DateTime,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
        nullable=False,
    )
