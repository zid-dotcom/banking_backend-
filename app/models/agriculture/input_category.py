from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
)

from app.core.database import Base


class AgricultureInputCategory(Base):
    __tablename__ = "agriculture_input_categories"

    id = Column(Integer, primary_key=True, index=True)

    category_name = Column(
        String(100),
        nullable=False,
        unique=True,
        index=True,
    )

    description = Column(String(500), nullable=True)

    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    created_by = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    updated_by = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    __table_args__ = (
        Index(
            "ix_agriculture_input_categories_active_name",
            "is_active",
            "category_name",
        ),
    )