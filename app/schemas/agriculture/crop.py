
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from datetime import datetime


class CropCreate(BaseModel):
    crop_code: str = Field(
        ...,
        min_length=2,
        max_length=30,
    )

    crop_name: str = Field(
        ...,
        min_length=2,
        max_length=150,
    )

    crop_category: str = Field(
        ...,
        min_length=2,
        max_length=100,
    )

    description: Optional[str] = Field(
        None,
        max_length=500,
    )

    duration_days: Optional[int] = Field(
        None,
        gt=0,
    )


class CropUpdate(BaseModel):
    crop_code: Optional[str] = Field(
        None,
        min_length=2,
        max_length=30,
    )

    crop_name: Optional[str] = Field(
        None,
        min_length=2,
        max_length=150,
    )

    crop_category: Optional[str] = Field(
        None,
        min_length=2,
        max_length=100,
    )

    description: Optional[str] = Field(
        None,
        max_length=500,
    )

    duration_days: Optional[int] = Field(
        None,
        gt=0,
    )


class CropResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    crop_code: str
    crop_name: str
    crop_category: str
    description: Optional[str] = None
    duration_days: Optional[int] = None
    is_active: bool
    created_by: Optional[int] = None
    updated_by: Optional[int] = None
    created_at: datetime
    updated_at: datetime
