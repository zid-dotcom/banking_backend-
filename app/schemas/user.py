from pydantic import BaseModel, Field


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8, max_length=100)
    full_name: str = Field(min_length=2, max_length=150)
    role_code: str
    office_code: str


class LoginFromEmployee(BaseModel):
    employee_code: str
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8, max_length=100)


class UserOut(BaseModel):
    id: int
    username: str
    full_name: str
    role_code: str
    office_code: str
    is_active: bool
    employee_code: str | None = Field(
        default=None,
        description="Employee code when this login is linked to an employee profile; otherwise null.",
    )