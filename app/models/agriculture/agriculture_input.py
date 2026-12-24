
from datetime import datetime
from secrets import token_hex

from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    UniqueConstraint,
    CheckConstraint,
    Index,
)

from app.core.database import Base


class AgricultureInput(Base):
    __tablename__ = "agriculture_inputs"

    __table_args__ = (
        UniqueConstraint(
            "input_code",
            name="uq_agriculture_inputs_input_code",
        ),
        CheckConstraint(
            "unit IN ('KG', 'LITRE', 'PACKET', 'BAG', 'NUMBER', 'HOUR')",
            name="ck_agriculture_inputs_unit",
        ),
        CheckConstraint(
            "status IN ('ACTIVE', 'INACTIVE')",
            name="ck_agriculture_inputs_status",
        ),
        Index(
            "ix_agriculture_inputs_category_id",
            "category_id",
        ),
        Index(
            "ix_agriculture_inputs_status",
            "status",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    input_code = Column(
        String(40),
        nullable=False,
        unique=True,
        default=lambda: f"AGR-INP-{token_hex(4).upper()}",
    )

    input_name = Column(
        String(150),
        nullable=False,
    )

    category_id = Column(
        Integer,
        ForeignKey(
            "agriculture_input_categories.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    unit = Column(
        String(20),
        nullable=False,
    )

    description = Column(
        Text,
        nullable=True,
    )

    status = Column(
        String(20),
        nullable=False,
        default="ACTIVE",
    )

    created_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )

    updated_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
