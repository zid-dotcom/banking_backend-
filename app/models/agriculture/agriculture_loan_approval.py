
from datetime import datetime

from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    DateTime,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    Index,
    Numeric,
)

from app.core.database import Base


class AgricultureLoanApproval(Base):
    __tablename__ = "agriculture_loan_approvals"

    __table_args__ = (
        UniqueConstraint(
            "application_id",
            name="uq_agri_loan_approval_application",
        ),
        CheckConstraint(
            "decision IN ('APPROVED', 'REJECTED')",
            name="ck_agri_loan_approval_decision",
        ),
        CheckConstraint(
            "approved_amount IS NULL OR approved_amount > 0",
            name="ck_agri_loan_approval_amount_positive",
        ),
        CheckConstraint(
            "interest_rate IS NULL OR interest_rate >= 0",
            name="ck_agri_loan_approval_interest_positive",
        ),
        CheckConstraint(
            "tenure_months IS NULL OR tenure_months > 0",
            name="ck_agri_loan_approval_tenure_positive",
        ),
        Index(
            "ix_agri_loan_approval_approved_by",
            "approved_by",
        ),
        Index(
            "ix_agri_loan_approval_date",
            "approved_at",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    application_id = Column(
        Integer,
        ForeignKey(
            "agriculture_loan_applications.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    decision = Column(String(20), nullable=False)

    # Final sanctioned terms. These are populated for APPROVED decisions.
    approved_amount = Column(Numeric(14, 2), nullable=True)
    interest_rate = Column(Numeric(5, 2), nullable=True)
    interest_type = Column(String(20), nullable=True)
    tenure_months = Column(Integer, nullable=True)
    repayment_frequency = Column(String(30), nullable=True)

    approval_remarks = Column(Text, nullable=True)
    rejection_reason = Column(Text, nullable=True)

    approved_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )

    approved_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )
