from sqlalchemy import Column, Integer, String
from app.core.database import Base


class Role(Base):
    __tablename__ = "roles"

    id = Column(Integer, primary_key=True)
    code = Column(String(50), unique=True, nullable=False)  # e.g. IT_ADMIN
    name = Column(String(100), nullable=False)              # e.g. IT Administrator