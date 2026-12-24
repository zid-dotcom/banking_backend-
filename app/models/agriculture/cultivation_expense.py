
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


class AgricultureCultivationExpense(Base):
    __tablename__ = "agriculture_cultivation_expenses"

    __table_args__ = (
        CheckConstraint(
            "amount > 0",
            name="ck_cultivation_expense_amount_positive",
        ),
        CheckConstraint(
            "quantity IS NULL OR quantity > 0",
            name="ck_cultivation_expense_quantity_positive",
        ),
        Index(
            "ix_cultivation_expense_cultivation_id",
            "cultivation_id",
        ),
        Index(
            "ix_cultivation_expense_type",
            "expense_type",
        ),
        Index(
            "ix_cultivation_expense_status",
            "status",
        ),
        Index(
            "ix_cultivation_expense_date",
            "expense_date",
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

    expense_type = Column(
        String(30),
        nullable=False,
    )

    expense_date = Column(
        Date,
        nullable=False,
    )

    description = Column(
        Text,
        nullable=False,
    )

    quantity = Column(
        Numeric(14, 3),
        nullable=True,
    )

    unit = Column(
        String(30),
        nullable=True,
    )

    amount = Column(
        Numeric(14, 2),
        nullable=False,
    )

    payment_method = Column(
        String(20),
        nullable=False,
        default="CASH",
    )

    reference_number = Column(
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
