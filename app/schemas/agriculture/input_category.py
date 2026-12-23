from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class InputCategoryCreate(BaseModel):
    category_name: str = Field(
        ...,
        min_length=2,
        max_length=100,
    )
    description: Optional[str] = Field(
        default=None,
        max_length=500,
    )

    @field_validator("category_name")
    @classmethod
    def validate_category_name(cls, value):
        value = value.strip()

        if not value:
            raise ValueError("Category name cannot be empty")

        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value):
        if value is not None:
            value = value.strip()
            return value or None

        return value


class InputCategoryUpdate(BaseModel):
    category_name: Optional[str] = Field(
        default=None,
        min_length=2,
        max_length=100,
    )
    description: Optional[str] = Field(
        default=None,
        max_length=500,
    )

    @field_validator("category_name")
    @classmethod
    def validate_category_name(cls, value):
        if value is not None:
            value = value.strip()

            if not value:
                raise ValueError("Category name cannot be empty")

        return value

    @field_validator("description")
    @classmethod
    def validate_description(cls, value):
        if value is not None:
            value = value.strip()
            return value or None

        return value


class InputCategoryStatusUpdate(BaseModel):
    is_active: bool


class InputCategoryResponse(BaseModel):
    id: int
    category_name: str
    description: Optional[str] = None
    is_active: bool
    created_by: Optional[int] = None
    updated_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)