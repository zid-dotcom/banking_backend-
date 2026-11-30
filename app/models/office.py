from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from app.core.database import Base


class Office(Base):
    __tablename__ = "offices"

    id = Column(Integer, primary_key=True)                      # internal ID, never changes
    code = Column(String(30), unique=True, nullable=False)      # display code, e.g. AFX-BR-KL-001
    name = Column(String(150), nullable=False)
    office_type = Column(String(30), nullable=False)            # central, state, district, branch, shop, warehouse, collection_centre
    parent_id = Column(Integer, ForeignKey("offices.id"), nullable=True)
    state_id = Column(Integer, ForeignKey("offices.id"), nullable=True)
    district_id = Column(Integer, ForeignKey("offices.id"), nullable=True)
    cost_centre = Column(String(50), nullable=True)
    status = Column(String(20), default="active", nullable=False)  # active, inactive. Never delete.
    created_at = Column(DateTime, default=datetime.utcnow)