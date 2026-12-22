
from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    DateTime,
    ForeignKey,
    CheckConstraint,
    Index,
    func,
)

from app.core.database import Base


class AgricultureCrop(Base):
    __tablename__ = "agriculture_crops"

    id = Column(Integer, primary_key=True, index=True)

    crop_code = Column(
        String(30),
        unique=True,
        nullable=False,
        index=True,
    )

    crop_name = Column(
        String(150),
        nullable=False,
        index=True,
    )

    crop_category = Column(
        String(100),
        nullable=False,
    )

    description = Column(
        String(500),
        nullable=True,
    )

    duration_days = Column(
        Integer,
        nullable=True,
    )

    is_active = Column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )

    created_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )

    updated_by = Column(
        Integer,
        ForeignKey("users.id"),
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
        CheckConstraint(
            "duration_days IS NULL OR duration_days > 0",
            name="ck_agriculture_crops_duration_positive",
        ),
        Index(
            "ix_agriculture_crops_active_name",
            "is_active",
            "crop_name",
        ),
    )
