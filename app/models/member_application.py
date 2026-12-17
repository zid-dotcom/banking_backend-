from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)

from app.core.database import Base


class MemberApplication(Base):
    __tablename__ = "member_applications"
    __table_args__ = (
        UniqueConstraint("application_code", name="uq_member_applications_code"),
        UniqueConstraint("aadhaar_lookup_hash", name="uq_member_applications_aadhaar_hash"),
        UniqueConstraint(
            "payment_transaction_id",
            name="uq_member_applications_payment_transaction_id",
        ),
        UniqueConstraint("member_code", name="uq_member_applications_member_code"),
        CheckConstraint(
            "payment_method IN ('online', 'cash')",
            name="ck_member_applications_payment_method",
        ),
        CheckConstraint(
            "payment_status IN ('pending_verification', 'awaiting_district_verification', "
            "'district_credited', 'district_not_credited', 'not_credited', 'received', "
            "'credited', 'rejected', 'cash_pending_cashier', 'cash_not_received', "
            "'cash_received', 'cash_approved')",
            name="ck_member_applications_payment_status",
        ),
        CheckConstraint(
            "application_status IN ('payment_pending', 'approval_pending', 'approved', 'rejected')",
            name="ck_member_applications_application_status",
        ),
    )

    id = Column(Integer, primary_key=True)
    application_code = Column(String(40), nullable=False)
    member_code = Column(String(40), nullable=True)
    full_name = Column(String(150), nullable=False)
    date_of_birth = Column(Date, nullable=True)
    phone = Column(String(20), nullable=False)
    email = Column(String(254), nullable=True)
    address = Column(Text, nullable=False)
    aadhaar_encrypted = Column(Text, nullable=False)
    aadhaar_last4 = Column(String(4), nullable=False)
    aadhaar_lookup_hash = Column(String(64), nullable=False)
    aadhaar_front_key = Column(String(300), nullable=False)
    aadhaar_back_key = Column(String(300), nullable=False)
    member_photo_key = Column(String(300), nullable=True)
    member_signature_key = Column(String(300), nullable=True)
    pan_encrypted = Column(Text, nullable=True)
    nominee_date_of_birth = Column(Date, nullable=True)
    nominee_name = Column(String(150), nullable=True)
    nominee_relationship = Column(String(60), nullable=True)
    nominee_phone = Column(String(20), nullable=True)
    nominee_aadhaar_encrypted = Column(Text, nullable=True)
    nominee_aadhaar_last4 = Column(String(4), nullable=True)
    nominee_aadhaar_front_key = Column(String(300), nullable=True)
    nominee_aadhaar_back_key = Column(String(300), nullable=True)
    nominee_pan_encrypted = Column(Text, nullable=True)
    nominee_pan_last4 = Column(String(4), nullable=True)
    payment_method = Column(String(20), nullable=False, default="online")
    payment_transaction_id = Column(String(120), nullable=True)
    payment_proof_key = Column(String(300), nullable=True)
    membership_fee = Column(Numeric(12, 2), nullable=False)
    payment_status = Column(String(30), nullable=False, default="pending_verification")
    application_status = Column(String(30), nullable=False, default="payment_pending")
    branch_office_id = Column(Integer, ForeignKey("offices.id"), nullable=False)
    submitted_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    registered_by_referral_code = Column(String(20), nullable=True)
    registered_by_staff_code = Column(String(50), nullable=True)
    registered_by_name = Column(String(150), nullable=True)
    registered_by_role = Column(String(50), nullable=True)
    referral_code = Column(String(20), nullable=True)
    referred_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    cash_received_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    cash_received_at = Column(DateTime, nullable=True)
    cashier_reviewed_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    cashier_reviewed_at = Column(DateTime, nullable=True)
    cashier_review_note = Column(Text, nullable=True)
    district_forwarded_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    district_forwarded_at = Column(DateTime, nullable=True)
    district_verified_by_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    district_verified_at = Column(DateTime, nullable=True)
    district_verification_note = Column(Text, nullable=True)
    branch_forwarded_to_manager_by_user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
    )
    branch_forwarded_to_manager_at = Column(DateTime, nullable=True)
    payment_reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    payment_reviewed_at = Column(DateTime, nullable=True)
    payment_review_note = Column(Text, nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime, nullable=True)
    rejection_reason = Column(Text, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    updated_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
