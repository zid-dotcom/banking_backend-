from sqlalchemy import (
    Column,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Index,
    Numeric,
    String,
    text,
)
from sqlalchemy.sql import func

from app.core.database import Base


class Share(Base):
    __tablename__ = "shares"

    __table_args__ = (
        CheckConstraint(
            "payment_method IN ('ONLINE', 'CASH')",
            name="check_share_payment_method",
        ),
        CheckConstraint(
            "number_of_shares > 0",
            name="check_number_of_shares_positive",
        ),
        CheckConstraint(
            "share_amount > 0 AND total_amount > 0",
            name="check_share_amount_positive",
        ),
        CheckConstraint(
            "source_type IN ('registration', 'purchase')",
            name="check_share_source_type",
        ),
        Index("ix_shares_member_code", "member_code"),
        Index("ix_shares_member_application_id", "member_application_id"),
        Index(
            "uq_shares_registration_application",
            "member_application_id",
            unique=True,
            sqlite_where=text("source_type = 'registration'"),
            postgresql_where=text("source_type = 'registration'"),
        ),
    )

    id = Column(Integer, primary_key=True, index=True)

    # --------------------------------
    # Member / Share Owner
    # --------------------------------

    # Linked member application; member code is assigned on approval.
    member_application_id = Column(
        Integer,
        ForeignKey("member_applications.id"),
        nullable=False,
    )

    # Actual membership code, e.g. VA001NJ
    member_code = Column(
        String(40),
        nullable=True,
    )

    # --------------------------------
    # Share Details
    # --------------------------------

    share_number = Column(
        String(50),
        unique=True,
        nullable=False,
    )

    number_of_shares = Column(
        Integer,
        nullable=False,
        default=1,
    )

    referral_code = Column(
        String(50),
        nullable=True,
        index=True,
    )

    source_type = Column(
        String(20),
        nullable=False,
        default="purchase",
    )

    # --------------------------------
    # Amount Details
    # --------------------------------

    share_amount = Column(
        Numeric(12, 2),
        nullable=False,
    )

    total_amount = Column(
        Numeric(12, 2),
        nullable=False,
    )

    # --------------------------------
    # Payment Details
    # --------------------------------

    payment_method = Column(
        String(20),
        nullable=False,
    )  # ONLINE / CASH
    
    # Online payment details
    transaction_id = Column(String(120), nullable=True)
    payment_proof = Column(String(500), nullable=True)

    status = Column(
        String(30),
        nullable=False,
        default="PENDING",
    )

    # --------------------------------
    # Form Submission
    # --------------------------------

    # Logged-in bank staff user ID
    submitted_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False,
    )

    submitted_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    # --------------------------------
    # Branch Accountant Verification
    # --------------------------------

    branch_accountant_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )

    branch_accountant_verified_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    branch_accountant_forwarded_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )

    branch_accountant_forwarded_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    # --------------------------------
    # District Accountant Credit
    # ONLINE only
    # --------------------------------

    district_accountant_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )

    district_accountant_verified_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    district_credited_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    # --------------------------------
    # Cashier Credit
    # CASH only
    # --------------------------------

    cashier_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )

    cashier_reviewed_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    cash_credited_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    # --------------------------------
    # Final Branch Accountant Verification
    # --------------------------------

    branch_verified_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )

    branch_verified_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    # --------------------------------
    # Branch Manager Approval
    # --------------------------------

    approved_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )

    approved_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    # --------------------------------
    # Rejection Details
    # --------------------------------

    rejected_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )

    rejected_at = Column(
        DateTime(timezone=True),
        nullable=True,
    )

    rejection_reason = Column(
        String(500),
        nullable=True,
    )

    # --------------------------------
    # Timestamps
    # --------------------------------

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
