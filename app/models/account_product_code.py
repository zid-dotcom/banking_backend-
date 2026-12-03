from datetime import datetime

from sqlalchemy import CheckConstraint, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from app.core.database import Base


class AccountProductCode(Base):
    __tablename__ = "account_product_codes"
    __table_args__ = (
        UniqueConstraint("product_type", name="uq_account_product_codes_product_type"),
        UniqueConstraint("bank_code", name="uq_account_product_codes_bank_code"),
        CheckConstraint(
            "product_type IN ('savings', 'fixed_deposit', 'recurring_deposit')",
            name="ck_account_product_codes_product_type",
        ),
    )

    id = Column(Integer, primary_key=True)
    product_type = Column(String(30), nullable=False)
    bank_code = Column(String(2), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
