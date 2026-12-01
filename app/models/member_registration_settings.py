from datetime import datetime

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, Numeric, String

from app.core.database import Base


class MemberRegistrationSettings(Base):
    __tablename__ = "member_registration_settings"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_member_registration_settings_singleton"),
        CheckConstraint("membership_fee > 0", name="ck_member_registration_fee_positive"),
    )

    id = Column(Integer, primary_key=True)
    membership_fee = Column(Numeric(12, 2), nullable=False)
    qr_image_url = Column(String(1000), nullable=False)
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    updated_at = Column(DateTime, nullable=False, default=datetime.utcnow, onupdate=datetime.utcnow)
