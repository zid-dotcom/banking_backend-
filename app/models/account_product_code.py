from datetime import datetime

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)

from app.core.database import Base


class AccountProductType(Base):
    __tablename__ = "account_product_types"
    __table_args__ = (
        UniqueConstraint(
            "product_type",
            name="uq_account_product_types_product_type",
        ),
    )

    id = Column(Integer, primary_key=True)
    product_type = Column(String(30), nullable=False)
    display_name = Column(String(100), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        server_default=func.now(),
    )


class AccountProductCode(Base):
    __tablename__ = "account_product_codes"
    __table_args__ = (
        UniqueConstraint("product_type", name="uq_account_product_codes_product_type"),
        UniqueConstraint("bank_code", name="uq_account_product_codes_bank_code"),
    )

    id = Column(Integer, primary_key=True)
    product_type = Column(String(30), nullable=False)
    bank_code = Column(String(2), nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)
