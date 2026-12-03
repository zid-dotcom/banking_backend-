from datetime import datetime
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    text,
)
from app.core.database import Base


class Office(Base):
    __tablename__ = "offices"
    __table_args__ = (
        Index(
            "uq_offices_district_account_number_code",
            "account_number_code",
            unique=True,
            postgresql_where=text(
                "office_type = 'district' AND account_number_code IS NOT NULL"
            ),
            sqlite_where=text(
                "office_type = 'district' AND account_number_code IS NOT NULL"
            ),
        ),
        Index(
            "uq_offices_branch_district_account_number_code",
            "district_id",
            "account_number_code",
            unique=True,
            postgresql_where=text(
                "office_type = 'branch' AND account_number_code IS NOT NULL"
            ),
            sqlite_where=text(
                "office_type = 'branch' AND account_number_code IS NOT NULL"
            ),
        ),
    )

    id = Column(Integer, primary_key=True)                      # internal ID, never changes
    code = Column(String(30), unique=True, nullable=False)      # display code, e.g. AFX-BR-KL-001
    account_number_code = Column(String(3), nullable=True)
    name = Column(String(150), nullable=False)
    office_type = Column(String(30), nullable=False)            # central, state, district, branch, shop, warehouse, collection_centre
    parent_id = Column(Integer, ForeignKey("offices.id"), nullable=True)
    state_id = Column(Integer, ForeignKey("offices.id"), nullable=True)
    district_id = Column(Integer, ForeignKey("offices.id"), nullable=True)
    cost_centre = Column(String(50), nullable=True)
    status = Column(String(20), default="active", nullable=False)  # active, inactive. Never delete.
    created_at = Column(DateTime, default=datetime.utcnow)