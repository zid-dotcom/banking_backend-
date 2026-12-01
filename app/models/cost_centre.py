from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from app.core.database import Base


class CostCentre(Base):
    __tablename__ = "cost_centres"
    __table_args__ = (
        UniqueConstraint("code", name="uq_cost_centres_code"),
        UniqueConstraint("branch_office_id", name="uq_cost_centres_branch_office_id"),
    )

    id = Column(Integer, primary_key=True)
    code = Column(String(20), nullable=False)
    name = Column(String(150), nullable=False)
    branch_office_id = Column(
        Integer,
        ForeignKey("offices.id"),
        nullable=True,
    )
    locked_at = Column(DateTime, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
