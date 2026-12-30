from datetime import datetime
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    Boolean,
    DateTime,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    Index,
    Numeric,
)

from app.core.database import Base


class AgricultureLoanVerification(Base):
    __tablename__ = "agriculture_loan_verifications"

    __table_args__ = (
        UniqueConstraint(
            "application_id",
            name="uq_agri_loan_verification_application",
        ),

        CheckConstraint(
            "decision IN ('VERIFIED', 'REJECTED')",
            name="ck_agri_loan_verification_decision",
        ),

        Index(
            "ix_agri_loan_verification_verifier",
            "verified_by",
        ),

        Index(
            "ix_agri_loan_verification_date",
            "verified_at",
        ),
    )

    id = Column(
        Integer,
        primary_key=True,
        index=True,
    )

    application_id = Column(
        Integer,
        ForeignKey(
            "agriculture_loan_applications.id",
            ondelete="RESTRICT",
        ),
        nullable=False,
    )

    # Verification checklist
    farmer_identity_verified = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    farmer_registration_verified = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    land_details_verified = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    cultivation_details_verified = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    income_details_verified = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    existing_loan_details_verified = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    documents_verified = Column(
        Boolean,
        nullable=False,
        default=False,
    )

    # Officer's findings
    verification_remarks = Column(
        Text,
        nullable=True,
    )

    recommended_amount = Column(
        Numeric(14, 2),
        nullable=True,
    )

    decision = Column(
        String(20),
        nullable=False,
    )

    rejection_reason = Column(
        Text,
        nullable=True,
    )

    verified_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )

    verified_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )

    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
    )
