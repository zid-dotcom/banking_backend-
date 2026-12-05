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


class ShareWorkflowReview(Base):
    __tablename__ = "share_workflow_reviews"
    __table_args__ = (
        Index("ix_share_workflow_reviews_share_id", "share_id", "id"),
        CheckConstraint(
            "stage IN ('submission', 'cashier', 'accountant', "
            "'online_accountant', 'district_forward', 'district_accountant', "
            "'branch_manager_forward', 'branch_manager')",
            name="ck_share_workflow_reviews_stage",
        ),
        CheckConstraint(
            "decision IN ('submitted', 'received', 'not_received', 'credited', "
            "'not_credited', 'forwarded_to_district', 'forwarded_to_manager', "
            "'approved', 'rejected')",
            name="ck_share_workflow_reviews_decision",
        ),
    )

    id = Column(Integer, primary_key=True)
    share_id = Column(Integer, ForeignKey("shares.id"), nullable=False)
    stage = Column(String(30), nullable=False)
    decision = Column(String(30), nullable=False)
    reviewed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewed_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    note = Column(Text, nullable=True)
