import re
from datetime import date
from decimal import Decimal
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class RegistrationOfficeOption(BaseModel):
    code: str
    name: str


class RegistrationOfficeOptionsOut(BaseModel):
    states: list[RegistrationOfficeOption]
    districts: list[RegistrationOfficeOption]
    branches: list[RegistrationOfficeOption]


class MemberApplicationSubmission(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    full_name: str = Field(min_length=2, max_length=150)
    date_of_birth: str | None = Field(default=None, max_length=10)
    phone: str = Field(min_length=7, max_length=16)
    email: str | None = Field(default=None, max_length=254)
    address: str = Field(min_length=5, max_length=2000)
    aadhaar_number: str = Field(pattern=r"^\d{12}$")
    pan_number: str | None = Field(default=None, max_length=10)
    nominee_name: str | None = Field(default=None, max_length=150)
    nominee_relationship: str | None = Field(default=None, max_length=60)
    nominee_phone: str | None = Field(default=None, min_length=7, max_length=16)
    payment_transaction_id: str = Field(min_length=3, max_length=120)

    @field_validator(
        "date_of_birth",
        "email",
        "pan_number",
        "nominee_name",
        "nominee_relationship",
        "nominee_phone",
        mode="before",
    )
    @classmethod
    def blank_optional_fields_to_none(cls, value: str | None) -> str | None:
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("phone", "nominee_phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"\+?[1-9]\d{6,14}", value):
            raise ValueError("Phone number must contain 7 to 15 digits and an optional leading +")
        return value

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str | None) -> str | None:
        if value is not None and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise ValueError("Enter a valid email address")
        return value

    @field_validator("date_of_birth")
    @classmethod
    def validate_date_of_birth(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                parsed_date = date.fromisoformat(value)
            except ValueError as exc:
                raise ValueError("date_of_birth must use YYYY-MM-DD format") from exc
            if parsed_date > date.today():
                raise ValueError("date_of_birth cannot be in the future")
        return value

    @field_validator("pan_number")
    @classmethod
    def validate_pan(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.upper()
            if not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", value):
                raise ValueError("PAN number must have a valid format")
        return value

    @model_validator(mode="after")
    def validate_nominee(self) -> Self:
        nominee_fields = (
            self.nominee_name,
            self.nominee_relationship,
            self.nominee_phone,
        )
        if any(nominee_fields) and not all(nominee_fields):
            raise ValueError(
                "Provide nominee_name, nominee_relationship, and nominee_phone together"
            )
        return self


class MemberApplicationSubmissionOut(BaseModel):
    application_code: str
    branch_office_code: str
    membership_fee: Decimal
    payment_status: str
    application_status: str
