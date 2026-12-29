from datetime import date, datetime
from decimal import Decimal
from typing import Optional, Literal

from pydantic import BaseModel, Field, ConfigDict, model_validator


class SupplierCreate(BaseModel):
    supplier_name: str = Field(min_length=2, max_length=150)
    contact_person: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None


class SupplierResponse(SupplierCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    supplier_code: str
    status: str
    created_at: datetime


class BuyerCreate(BaseModel):
    buyer_name: str = Field(min_length=2, max_length=150)
    buyer_type: str = "CUSTOMER"
    contact_person: Optional[str] = None
    phone: Optional[str] = None
    email: Optional[str] = None
    address: Optional[str] = None


class BuyerResponse(BuyerCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    buyer_code: str
    status: str
    created_at: datetime


class ProcurementCreate(BaseModel):
    item_type: Literal["CROP", "INPUT"]

    crop_id: Optional[int] = None
    input_id: Optional[int] = None
    harvest_id: Optional[int] = None
    farmer_id: Optional[int] = None
    supplier_id: Optional[int] = None

    procurement_date: date
    quantity: Decimal = Field(gt=0)
    unit: str = Field(min_length=1, max_length=30)
    unit_price: Decimal = Field(ge=0)

    payment_method: Literal["CASH", "BANK", "UPI", "CHEQUE"] = "CASH"
    payment_status: Literal["PENDING", "PAID", "PARTIAL"] = "PENDING"
    transaction_reference: Optional[str] = None

    storage_location: Optional[str] = "MAIN"
    remarks: Optional[str] = None

    @model_validator(mode="after")
    def validate_item(self):
        if self.item_type == "CROP":
            if not all([self.crop_id, self.harvest_id, self.farmer_id]):
                raise ValueError(
                    "Crop procurement requires crop_id, harvest_id and farmer_id"
                )
            if self.input_id or self.supplier_id:
                raise ValueError(
                    "Crop procurement cannot contain input_id or supplier_id"
                )

        if self.item_type == "INPUT":
            if not all([self.input_id, self.supplier_id]):
                raise ValueError(
                    "Input procurement requires input_id and supplier_id"
                )
            if self.crop_id or self.harvest_id or self.farmer_id:
                raise ValueError(
                    "Input procurement cannot contain crop or farmer fields"
                )

        return self


class ProcurementResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    procurement_code: str
    item_type: str
    crop_id: Optional[int]
    input_id: Optional[int]
    harvest_id: Optional[int]
    farmer_id: Optional[int]
    supplier_id: Optional[int]
    procurement_date: date
    quantity: Decimal
    unit: str
    unit_price: Decimal
    total_amount: Decimal
    payment_method: Optional[str]
    payment_status: Optional[str]
    transaction_reference: Optional[str]
    storage_location: Optional[str]
    status: str
    rejection_reason: Optional[str]
    approved_at: Optional[datetime]
    created_at: datetime


class SaleCreate(BaseModel):
    item_type: Literal["CROP", "INPUT"]
    item_id: int = Field(gt=0)

    buyer_id: Optional[int] = None
    farmer_id: Optional[int] = None

    stock_id: int = Field(gt=0)
    sale_date: date

    quantity: Decimal = Field(gt=0)
    unit: str
    unit_price: Decimal = Field(ge=0)

    payment_method: Literal["CASH", "BANK", "UPI", "CHEQUE"] = "CASH"
    payment_status: Literal["PENDING", "PAID", "PARTIAL"] = "PENDING"
    transaction_reference: Optional[str] = None
    remarks: Optional[str] = None

    @model_validator(mode="after")
    def validate_customer(self):
        if self.item_type == "CROP":
            if not self.buyer_id or self.farmer_id:
                raise ValueError(
                    "Crop sale requires buyer_id and no farmer_id"
                )

        if self.item_type == "INPUT":
            if not self.farmer_id or self.buyer_id:
                raise ValueError(
                    "Input sale requires farmer_id and no buyer_id"
                )

        return self


class SaleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    sale_code: str
    item_type: str
    item_id: int
    buyer_id: Optional[int]
    farmer_id: Optional[int]
    stock_id: int
    sale_date: date
    quantity: Decimal
    unit: str
    unit_price: Decimal
    total_amount: Decimal
    payment_method: Optional[str]
    payment_status: Optional[str]
    transaction_reference: Optional[str]
    status: str
    rejection_reason: Optional[str]
    approved_at: Optional[datetime]
    created_at: datetime


class StatusUpdate(BaseModel):
    status: Literal["SUBMITTED", "APPROVED", "REJECTED", "CANCELLED"]
    rejection_reason: Optional[str] = None

    @model_validator(mode="after")
    def check_rejection(self):
        if self.status == "REJECTED" and not self.rejection_reason:
            raise ValueError("rejection_reason is required")
        return self
