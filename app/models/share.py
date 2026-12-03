
from sqlalchemy import (
    Column,
    Integer,
    String,
    Numeric,
    DateTime,
    ForeignKey,
    CheckConstraint
)
from sqlalchemy.sql import func
from app.core.database import Base


class Share(Base):
    __tablename__ = "shares"

    id = Column(Integer, primary_key=True, index=True)

    # Share owner
    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    # Share details
    share_number = Column(
        String(50),
        unique=True,
        nullable=False
    )

    number_of_shares = Column(
        Integer,
        nullable=False,
        default=1
    )

    referral_code = Column(
        String(50),
        nullable=True,
        index=True
    )

    # Amount details
    share_amount = Column(Numeric(12, 2), nullable=False)
    total_amount = Column(Numeric(12, 2), nullable=False)

    # Payment details
    payment_method = Column(
        String(20),
        nullable=False
    )  # ONLINE / CASH

    # Overall application status
    status = Column(
        String(30),
        nullable=False,
        default="PENDING"
    )

    # --------------------------------
    # Form submission
    # --------------------------------
    submitted_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    submitted_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    # --------------------------------
    # Branch accountant verification
    # --------------------------------
    branch_accountant_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True
    )

    branch_accountant_verified_at = Column(
        DateTime(timezone=True),
        nullable=True
    )

    # --------------------------------
    # District accountant credit
    # ONLINE only
    # --------------------------------
    district_accountant_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True
    )

    district_credited_at = Column(
        DateTime(timezone=True),
        nullable=True
    )

    # --------------------------------
    # Cashier credit
    # CASH only
    # --------------------------------
    cashier_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True
    )

    cash_credited_at = Column(
        DateTime(timezone=True),
        nullable=True
    )

    # --------------------------------
    # Final branch accountant verification
    # --------------------------------
    branch_verified_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True
    )

    branch_verified_at = Column(
        DateTime(timezone=True),
        nullable=True
    )

    # --------------------------------
    # Branch manager approval
    # --------------------------------
    approved_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True
    )

    approved_at = Column(
        DateTime(timezone=True),
        nullable=True
    )

    # --------------------------------
    # Rejection details
    # --------------------------------
    rejected_by = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True
    )

    rejected_at = Column(
        DateTime(timezone=True),
        nullable=True
    )

    rejection_reason = Column(
        String(500),
        nullable=True
    )

    # --------------------------------
    # Timestamps
    # --------------------------------
    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "payment_method IN ('ONLINE', 'CASH')",
            name="check_share_payment_method"
        ),
    )
