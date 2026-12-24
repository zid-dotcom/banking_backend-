
from datetime import datetime
from typing import Optional

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


ALLOWED_UNITS = {
    "KG",
    "LITRE",
    "PACKET",
    "BAG",
    "NUMBER",
    "HOUR",


}


class AgricultureInputCreate(BaseModel):

    input_name: str = Field(
        min_length=2,
        max_length=150,
    )

    category_id: int = Field(gt=0)

    unit: str

    description: Optional[str] = None

    @field_validator("input_name")
    @classmethod
    def validate_input_name(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Input name cannot be empty")

        return value

    @field_validator("unit")
    @classmethod
    def validate_unit(cls, value):
        value = value.strip().upper()

        if value not in ALLOWED_UNITS:
            raise ValueError(
                f"Invalid unit. Allowed units: "
                f"{', '.join(sorted(ALLOWED_UNITS))}"
            )

        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value):
        if value is not None:
            value = value.strip()

            if not value:
                return None

        return value


class AgricultureInputUpdate(BaseModel):

    input_name: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=150,
    )

    category_id: Optional[int] = Field(
        default=None,
        gt=0,
    )

    unit: Optional[str] = None

    description: Optional[str] = None

    status: Optional[str] = None

    @field_validator("input_name")
    @classmethod
    def validate_input_name(cls, value):
        if value is not None:
            value = value.strip()

            if not value:
                raise ValueError("Input name cannot be empty")

        return value

    @field_validator("unit")
    @classmethod
    def validate_unit(cls, value):
        if value is not None:
            value = value.strip().upper()

            if value not in ALLOWED_UNITS:
                raise ValueError(
                    f"Invalid unit. Allowed units: "
                    f"{', '.join(sorted(ALLOWED_UNITS))}"
                )

        return value

    @field_validator("status")
    @classmethod
    def validate_status(cls, value):
        if value is not None:
            value = value.strip().upper()

            if value not in {"ACTIVE", "INACTIVE"}:
                raise ValueError(
                    "Status must be ACTIVE or INACTIVE"
                )

        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value):
        if value is not None:
            value = value.strip()

            if not value:
                return None

        return value


class AgricultureInputResponse(BaseModel):

    model_config = ConfigDict(from_attributes=True)

    id: int
    input_code: str
    input_name: str

    category_id: int
    category_name: str

    unit: str
    description: Optional[str]

    status: str

    created_by: int
    updated_by: Optional[int]

    created_at: datetime
    updated_at: datetime
