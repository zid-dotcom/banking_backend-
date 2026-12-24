from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)

from app.core.database import Base


class FixedDepositApplicationReview(Base):
    __tablename__ = "fixed_deposit_application_reviews"
    __table_args__ = (
        CheckConstraint(
            "stage IN ('cashier', 'accountant', 'manager', "
            "'online_accountant', 'district_forward', 'district_accountant', "
            "'branch_manager_forward')",
            name="ck_fixed_deposit_application_reviews_stage",
        ),
        CheckConstraint(
            "decision IN ('received', 'not_received', 'approved', "
            "'not_approved', 'rejected', 'credited', 'not_credited', "
            "'forwarded_to_district', 'forwarded_to_manager')",
            name="ck_fixed_deposit_application_reviews_decision",
        ),
        Index(
            "ix_fixed_deposit_application_reviews_application_id",
            "application_id",
            "id",
        ),
    )

    id = Column(Integer, primary_key=True)
    application_id = Column(
        Integer,
        ForeignKey("fixed_deposit_account_applications.id"),
        nullable=False,
    )
    stage = Column(String(30), nullable=False)
    decision = Column(String(20), nullable=False)
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewed_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    note = Column(Text, nullable=True)
