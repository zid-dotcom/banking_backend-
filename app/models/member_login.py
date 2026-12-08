from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from app.core.database import Base


class MemberLogin(Base):
    __tablename__ = "member_logins"
    __table_args__ = (
        UniqueConstraint(
            "member_application_id",
            name="uq_member_logins_member_application_id",
        ),
    )

    id = Column(Integer, primary_key=True)
    member_application_id = Column(
        Integer,
        ForeignKey(
            "member_applications.id",
            name="fk_member_logins_member_application_id_member_applications",
        ),
        nullable=False,
    )
    password_hash = Column(String(255), nullable=True)
    activation_code_hash = Column(String(64), nullable=True)
    activation_expires_at = Column(DateTime, nullable=True)
    activation_issued_by_user_id = Column(
        Integer,
        ForeignKey("users.id", name="fk_member_logins_issued_by_users"),
        nullable=True,
    )
    activation_issued_at = Column(DateTime, nullable=True)
    activated_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
