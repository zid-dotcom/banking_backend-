from sqlalchemy import Column, Integer, Numeric, Boolean, DateTime
from sqlalchemy.sql import func

from app.core.database import Base


class ShareSetting(Base):
    __tablename__ = "share_settings"

    id = Column(Integer, primary_key=True, index=True)

    share_amount = Column(Numeric(12, 2), nullable=False)

    is_active = Column(Boolean, default=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )