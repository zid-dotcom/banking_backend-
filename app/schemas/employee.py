from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class DesignationOut(BaseModel):
    id: int
    code: str
    name: str


class EmployeeCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    role_code: str                      # from GET /hr/designations
    office_code: str                    # from GET /hr/offices
    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=150)
    joining_date: date | None = None    # empty = today


class EmployeeUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    role_code: str | None = None
    office_code: str | None = None
    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=150)
    joining_date: date | None = None


class EmployeeStatusUpdate(BaseModel):
    status: Literal["active", "inactive"]


class EmployeeCreatorOut(BaseModel):
    full_name: str
    username: str
    role_code: str
    role_name: str


class EmployeeOut(BaseModel):
    id: int
    employee_code: str
    full_name: str
    role_code: str
    role_name: str
    office_code: str | None
    created_by: EmployeeCreatorOut
    phone: str | None
    email: str | None
    joining_date: date | None
    status: str