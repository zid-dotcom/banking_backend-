from datetime import datetime, date
from sqlalchemy import Column, Integer, String, Date, DateTime, ForeignKey
from app.core.database import Base


class Employee(Base):
    __tablename__ = "employees"

    id = Column(Integer, primary_key=True)
    employee_code = Column(String(20), unique=True, nullable=False)   # e.g. KOC001, auto from office name
    full_name = Column(String(150), nullable=False)
    designation_role_id = Column(Integer, ForeignKey("roles.id"), nullable=False)  # Branch Manager, Cashier...
    office_id = Column(Integer, ForeignKey("offices.id"), nullable=True)  # empty until office exists
    phone = Column(String(20), nullable=True)
    email = Column(String(150), nullable=True)
    address = Column(String(500), nullable=True)
    aadhaar_last4 = Column(String(4), nullable=True)
    joining_date = Column(Date, default=date.today)
    status = Column(String(20), default="active", nullable=False)     # active, inactive. Never delete.
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)