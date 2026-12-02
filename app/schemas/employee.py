from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator


class DesignationOut(BaseModel):
    id: int
    code: str
    name: str


class EmployeeCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    role_code: str                      # from GET /hr/designations
    office_code: str                    # from GET /hr/offices
    phone: str | None = Field(default=None, max_length=20, description="Employee's personal phone number")
    email: str | None = Field(default=None, max_length=150)
    address: str | None = Field(default=None, max_length=500)
    aadhaar_number: str | None = Field(
        default=None,
        min_length=12,
        max_length=12,
        pattern=r"^[0-9]{12}$",
        description="12-digit Aadhaar number. Only its last four digits are stored.",
    )
    joining_date: date | None = None    # empty = today
    password: str = Field(min_length=8, max_length=100)

    @field_validator("password")
    @classmethod
    def password_fits_bcrypt(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password must be at most 72 UTF-8 bytes")
        return value

class EmployeeUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    role_code: str | None = None
    office_code: str | None = None
    phone: str | None = Field(default=None, max_length=20)
    email: str | None = Field(default=None, max_length=150)
    address: str | None = Field(default=None, max_length=500)
    aadhaar_number: str | None = Field(
        default=None,
        min_length=12,
        max_length=12,
        pattern=r"^[0-9]{12}$",
        description="12-digit Aadhaar number. Only its last four digits are stored.",
    )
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
    referral_code: str | None = None
    phone: str | None
    email: str | None
    address: str | None
    aadhaar_last4: str | None
    joining_date: date | None
    status: str