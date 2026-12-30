from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Numeric,
    DateTime,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    Index,
)

from app.core.database import Base


class AgricultureLoanApplication(Base):
    __tablename__ = "agriculture_loan_applications"

    __table_args__ = (
        UniqueConstraint(
            "application_number",
            name="uq_agri_loan_application_number",
        ),
        CheckConstraint(
            "requested_amount > 0",
            name="ck_agri_loan_requested_amount",
        ),
        CheckConstraint(
            "tenure_months > 0",
            name="ck_agri_loan_application_tenure",
        ),
        CheckConstraint(
            "interest_rate >= 0 AND interest_rate <= 100",
            name="ck_agri_loan_application_interest",
        ),
        CheckConstraint(
            "status IN ('DRAFT', 'SUBMITTED', 'UNDER_VERIFICATION', "
            "'APPROVED', 'REJECTED', 'CANCELLED')",
            name="ck_agri_loan_application_status",
        ),
        Index(
            "ix_agri_loan_application_farmer",
            "farmer_id",
        ),
        Index(
            "ix_agri_loan_application_scheme",
            "scheme_id",
        ),
        Index(
            "ix_agri_loan_application_status",
            "status",
        ),
        Index(
            "ix_agri_loan_application_date",
            "application_date",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    application_number = Column(
        String(40),
        nullable=False,
    )

    farmer_id = Column(
        Integer,
        ForeignKey("agriculture_farmers.id"),
        nullable=False,
    )

    scheme_id = Column(
        Integer,
        ForeignKey("agriculture_loan_schemes.id"),
        nullable=False,
    )

    requested_amount = Column(
        Numeric(14, 2),
        nullable=False,
    )

    interest_rate = Column(
        Numeric(5, 2),
        nullable=False,
    )

    tenure_months = Column(
        Integer,
        nullable=False,
    )

    interest_type = Column(
        String(20),
        nullable=False,
    )

    repayment_frequency = Column(
        String(20),
        nullable=False,
    )

    loan_purpose = Column(
        Text,
        nullable=False,
    )

    agricultural_activity = Column(
        String(200),
        nullable=True,
    )

    expected_income = Column(
        Numeric(14, 2),
        nullable=True,
    )

    existing_loan_details = Column(
        Text,
        nullable=True,
    )

    remarks = Column(
        Text,
        nullable=True,
    )

    status = Column(
        String(30),
        nullable=False,
        default="DRAFT",
    )

    application_date = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    submitted_at = Column(
        DateTime,
        nullable=True,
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