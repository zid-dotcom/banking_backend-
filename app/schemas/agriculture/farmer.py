import re

from datetime import datetime
from typing import Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)


def validate_bank_details(values: dict):
    """
    Bank details are optional.

    If any bank details are provided, these fields are mandatory:
    - Account holder name
    - Bank name
    - Account number
    - IFSC code
    """

    bank_fields = [
        "bank_account_holder_name",
        "bank_name",
        "bank_branch",
        "bank_account_number",
        "bank_ifsc_code",
        "bank_account_type",
    ]

    has_bank_details = any(
        values.get(field) not in (None, "")
        for field in bank_fields
    )

    if not has_bank_details:
        return values

    required_fields = [
        "bank_account_holder_name",
        "bank_name",
        "bank_account_number",
        "bank_ifsc_code",
    ]

    for field in required_fields:
        if not values.get(field):
            raise ValueError(
                f"{field.replace('_', ' ').title()} is required "
                "when bank details are provided"
            )

    return values


class FarmerCreate(BaseModel):

    member_application_id: int = Field(gt=0)

    farming_type: str = "OWNER"

    occupation: Optional[str] = Field(
        default=None,
        max_length=100,
    )

    agricultural_experience_years: Optional[int] = Field(
        default=None,
        ge=0,
        le=100,
    )

    village: Optional[str] = Field(default=None, max_length=150)
    panchayat: Optional[str] = Field(default=None, max_length=150)
    taluk: Optional[str] = Field(default=None, max_length=150)
    district: Optional[str] = Field(default=None, max_length=150)
    state: Optional[str] = Field(default="Kerala", max_length=150)
    pincode: Optional[str] = Field(default=None, max_length=10)

    alternative_phone: Optional[str] = Field(
        default=None,
        max_length=20,
    )

    remarks: Optional[str] = None

    # BANK DETAILS

    bank_account_holder_name: Optional[str] = Field(
        default=None,
        max_length=150,
    )

    bank_name: Optional[str] = Field(
        default=None,
        max_length=150,
    )

    bank_branch: Optional[str] = Field(
        default=None,
        max_length=150,
    )

    bank_account_number: Optional[str] = Field(
        default=None,
        min_length=6,
        max_length=18,
    )

    bank_ifsc_code: Optional[str] = Field(
        default=None,
        min_length=11,
        max_length=11,
    )

    bank_account_type: Optional[str] = None

    @field_validator("farming_type")
    @classmethod
    def validate_farming_type(cls, value):
        value = value.strip().upper()

        if value not in ("OWNER", "TENANT", "BOTH"):
            raise ValueError(
                "Farming type must be OWNER, TENANT or BOTH"
            )

        return value

    @field_validator(
        "bank_account_holder_name",
        "bank_name",
        "bank_branch",
    )
    @classmethod
    def clean_bank_text(cls, value):
        if value is not None:
            value = value.strip()
            return value or None

        return value

    @field_validator("bank_account_number")
    @classmethod
    def validate_account_number(cls, value):
        if value is not None:
            value = value.strip()

            if not value:
                return None

            if not re.fullmatch(r"[0-9]{6,18}", value):
                raise ValueError(
                    "Bank account number must contain 6 to 18 digits"
                )

        return value

    @field_validator("bank_ifsc_code")
    @classmethod
    def validate_ifsc(cls, value):
        if value is not None:
            value = value.strip().upper()

            if not value:
                return None

            if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", value):
                raise ValueError("Invalid IFSC code")

        return value

    @field_validator("bank_account_type")
    @classmethod
    def validate_account_type(cls, value):
        if value is not None:
            value = value.strip().upper()

            if value not in ("SAVINGS", "CURRENT"):
                raise ValueError(
                    "Account type must be SAVINGS or CURRENT"
                )

        return value

    @model_validator(mode="after")
    def validate_complete_bank_details(self):
        validate_bank_details(
            self.model_dump()
        )

        return self


class FarmerUpdate(BaseModel):

    farming_type: Optional[str] = None
    occupation: Optional[str] = Field(default=None, max_length=100)

    agricultural_experience_years: Optional[int] = Field(
        default=None,
        ge=0,
        le=100,
    )

    village: Optional[str] = Field(default=None, max_length=150)
    panchayat: Optional[str] = Field(default=None, max_length=150)
    taluk: Optional[str] = Field(default=None, max_length=150)
    district: Optional[str] = Field(default=None, max_length=150)
    state: Optional[str] = Field(default=None, max_length=150)
    pincode: Optional[str] = Field(default=None, max_length=10)

    alternative_phone: Optional[str] = Field(
        default=None,
        max_length=20,
    )

    remarks: Optional[str] = None

    status: Optional[str] = None

    # BANK DETAILS

    bank_account_holder_name: Optional[str] = Field(
        default=None,
        max_length=150,
    )

    bank_name: Optional[str] = Field(
        default=None,
        max_length=150,
    )

    bank_branch: Optional[str] = Field(
        default=None,
        max_length=150,
    )

    bank_account_number: Optional[str] = Field(
        default=None,
        min_length=6,
        max_length=18,
    )

    bank_ifsc_code: Optional[str] = Field(
        default=None,
        min_length=11,
        max_length=11,
    )

    bank_account_type: Optional[str] = None

    @field_validator("farming_type")
    @classmethod
    def validate_farming_type(cls, value):
        if value is not None:
            value = value.strip().upper()

            if value not in ("OWNER", "TENANT", "BOTH"):
                raise ValueError(
                    "Farming type must be OWNER, TENANT or BOTH"
                )

        return value

    @field_validator(
        "bank_account_holder_name",
        "bank_name",
        "bank_branch",
    )
    @classmethod
    def clean_bank_text(cls, value):
        if value is not None:
            value = value.strip()
            return value or None

        return value

    @field_validator("bank_account_number")
    @classmethod
    def validate_account_number(cls, value):
        if value is not None:
            value = value.strip()

            if not value:
                return None

            if not re.fullmatch(r"[0-9]{6,18}", value):
                raise ValueError(
                    "Bank account number must contain 6 to 18 digits"
                )

        return value

    @field_validator("bank_ifsc_code")
    @classmethod
    def validate_ifsc(cls, value):
        if value is not None:
            value = value.strip().upper()

            if not value:
                return None

            if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", value):
                raise ValueError("Invalid IFSC code")

        return value

    @field_validator("bank_account_type")
    @classmethod
    def validate_account_type(cls, value):
        if value is not None:
            value = value.strip().upper()

            if value not in ("SAVINGS", "CURRENT"):
                raise ValueError(
                    "Account type must be SAVINGS or CURRENT"
                )

        return value

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        if value is not None:
            value = value.strip().upper()

            if value not in ("ACTIVE", "INACTIVE"):
                raise ValueError(
                    "Status must be ACTIVE or INACTIVE"
                )

        return value


class FarmerResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    farmer_code: str
    member_application_id: int
    branch_office_id: int

    farming_type: str
    occupation: Optional[str]
    agricultural_experience_years: Optional[int]

    village: Optional[str]
    panchayat: Optional[str]
    taluk: Optional[str]
    district: Optional[str]
    state: Optional[str]
    pincode: Optional[str]

    alternative_phone: Optional[str]
    remarks: Optional[str]

    # BANK DETAILS
    # bank_account_number is a model property returning a masked value.

    bank_account_holder_name: Optional[str] = None
    bank_name: Optional[str] = None
    bank_branch: Optional[str] = None
    bank_account_number: Optional[str] = None
    bank_ifsc_code: Optional[str] = None
    bank_account_type: Optional[str] = None

    status: str

    created_by: int
    updated_by: Optional[int] = None

    created_at: datetime
    updated_at: datetime