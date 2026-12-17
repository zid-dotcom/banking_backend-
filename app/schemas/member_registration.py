import re
from datetime import datetime, date
from decimal import Decimal
from typing import Literal, Self
from zoneinfo import ZoneInfo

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

    payment_method: Literal["online", "cash"] = "online"
    full_name: str = Field(min_length=2, max_length=150)
    date_of_birth: str = Field(max_length=10)
    phone: str = Field(min_length=7, max_length=16)
    email: str | None = Field(default=None, max_length=254)
    address: str = Field(min_length=5, max_length=2000)
    aadhaar_number: str = Field(pattern=r"^\d{12}$")
    pan_number: str | None = Field(default=None, max_length=10)
    nominee_name: str = Field(min_length=2, max_length=150)
    nominee_relationship: str = Field(min_length=1, max_length=60)
    nominee_date_of_birth: str = Field(max_length=10)
    nominee_phone: str = Field(min_length=7, max_length=16)
    nominee_aadhaar_number: str = Field(pattern=r"^\d{12}$")
    nominee_pan_number: str | None = Field(default=None, max_length=10)
    referral_code: str | None = Field(default=None, min_length=4, max_length=20)
    payment_transaction_id: str | None = Field(default=None, min_length=3, max_length=120)

    @field_validator(
        "date_of_birth",
        "email",
        "pan_number",
        "nominee_pan_number",
        "referral_code",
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
    def validate_date_of_birth(cls, value: str) -> str:
        try:
            parsed_date = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError("date_of_birth must use YYYY-MM-DD format") from exc
        today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
        age = today.year - parsed_date.year - (
            (today.month, today.day) < (parsed_date.month, parsed_date.day)
        )
        if age < 18:
            raise ValueError("Member must be at least 18 years old")
        return value

    @field_validator("nominee_date_of_birth")
    @classmethod
    def validate_nominee_date_of_birth(cls, value: str) -> str:
        try:
            parsed_date = date.fromisoformat(value)
        except ValueError as exc:
            raise ValueError(
                "nominee_date_of_birth must use YYYY-MM-DD format"
            ) from exc
        if parsed_date > datetime.now(ZoneInfo("Asia/Kolkata")).date():
            raise ValueError("nominee_date_of_birth cannot be in the future")
        return value

    @field_validator("pan_number", "nominee_pan_number")
    @classmethod
    def validate_pan(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.upper()
            if not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", value):
                raise ValueError("PAN number must have a valid format")
        return value

    @field_validator("referral_code")
    @classmethod
    def normalize_referral_code(cls, value: str | None) -> str | None:
        if value is not None:
            value = value.upper()
            if not re.fullmatch(r"[A-Z0-9-]{4,20}", value):
                raise ValueError("Referral code format is invalid")
        return value

    @model_validator(mode="after")
    def validate_nominee(self) -> Self:
        nominee_fields = (
            self.nominee_name,
            self.nominee_relationship,
            self.nominee_phone,
        )
        if not all(nominee_fields):
            raise ValueError(
                "Nominee name, relationship, and phone are required"
            )
        if self.payment_method == "online" and not self.payment_transaction_id:
            raise ValueError("payment_transaction_id is required for online payments")
        if self.payment_method == "cash" and self.payment_transaction_id:
            raise ValueError("payment_transaction_id is only used for online payments")
        return self


class RegisteredByOut(BaseModel):
    referral_code: str | None
    staff_code: str
    name: str
    role: str


class WorkflowActorOut(BaseModel):
    user_id: int
    name: str
    username: str
    staff_code: str
    role: str
    role_code: str


class MemberRegistrationWorkflowAuditOut(BaseModel):
    submitted_by: WorkflowActorOut | None = None
    cash_received_by: WorkflowActorOut | None = None
    cash_received_at: datetime | None = None
    cashier_reviewed_by: WorkflowActorOut | None = None
    cashier_reviewed_at: datetime | None = None
    cashier_review_note: str | None = None
    payment_reviewed_by: WorkflowActorOut | None = None
    payment_reviewed_at: datetime | None = None
    payment_review_note: str | None = None
    district_forwarded_by: WorkflowActorOut | None = None
    district_forwarded_at: datetime | None = None
    district_verified_by: WorkflowActorOut | None = None
    district_verified_at: datetime | None = None
    district_verification_note: str | None = None
    branch_forwarded_to_manager_by: WorkflowActorOut | None = None
    branch_forwarded_to_manager_at: datetime | None = None
    final_decision_by: WorkflowActorOut | None = None
    final_decision_at: datetime | None = None
    final_decision_status: Literal["approved", "rejected"] | None = None
    final_decision_note: str | None = None


class InitialRegistrationSharesOut(BaseModel):
    share_number: str
    number_of_shares: int
    share_amount: Decimal
    total_amount: Decimal
    status: str


class MemberApplicationSubmissionOut(BaseModel):
    application_code: str
    branch_office_code: str
    membership_fee: Decimal
    registration_shares: InitialRegistrationSharesOut
    total_due: Decimal
    payment_method: str
    payment_status: str
    application_status: str
    registered_by: RegisteredByOut
    workflow_audit: MemberRegistrationWorkflowAuditOut = Field(
        default_factory=MemberRegistrationWorkflowAuditOut
    )


class ReferralCodeOut(BaseModel):
    referral_code: str
    person_name: str


class PendingPaymentApplicationOut(BaseModel):
    application_code: str
    full_name: str
    date_of_birth: date | None = None
    phone: str
    email: str | None = None
    address: str
    aadhaar_number: str
    aadhaar_last4: str
    pan_number: str | None = None
    pan_last4: str | None = None
    aadhaar_front_url: str
    aadhaar_back_url: str
    member_photo_url: str | None = None
    member_signature_url: str | None = None
    payment_transaction_id: str
    membership_fee: Decimal
    registration_shares: InitialRegistrationSharesOut | None = None
    total_due: Decimal
    payment_screenshot_url: str | None = None
    payment_method: str
    payment_status: str
    nominee_name: str | None = None
    nominee_relationship: str | None = None
    nominee_phone: str | None = None
    nominee_date_of_birth: date | None = None
    nominee_aadhaar_number: str | None = None
    nominee_aadhaar_last4: str | None = None
    nominee_pan_number: str | None = None
    nominee_aadhaar_front_url: str | None = None
    nominee_aadhaar_back_url: str | None = None
    nominee_pan_last4: str | None = None
    referral_code: str | None
    referral_person_name: str | None
    registered_by: RegisteredByOut | None = None
    workflow_audit: MemberRegistrationWorkflowAuditOut = Field(
        default_factory=MemberRegistrationWorkflowAuditOut
    )
    created_at: datetime


class PaymentVerificationDecision(BaseModel):
    status: Literal["credited", "not_credited"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_not_credited_note(self) -> Self:
        if self.status == "not_credited" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when marking payment not credited")
        return self


class PaymentVerificationOut(BaseModel):
    application_code: str
    payment_status: str
    application_status: str
    payment_review_note: str | None
    registration_shares: InitialRegistrationSharesOut | None = None
    total_due: Decimal
    workflow_audit: MemberRegistrationWorkflowAuditOut = Field(
        default_factory=MemberRegistrationWorkflowAuditOut
    )


class PendingCashApplicationOut(BaseModel):
    application_code: str
    full_name: str
    date_of_birth: date | None = None
    phone: str
    email: str | None = None
    address: str
    aadhaar_number: str
    aadhaar_last4: str
    pan_number: str | None = None
    pan_last4: str | None = None
    aadhaar_front_url: str
    aadhaar_back_url: str
    member_photo_url: str | None = None
    member_signature_url: str | None = None
    payment_screenshot_url: str | None = None
    nominee_name: str | None = None
    nominee_relationship: str | None = None
    nominee_phone: str | None = None
    nominee_date_of_birth: date | None = None
    nominee_aadhaar_number: str | None = None
    nominee_aadhaar_last4: str | None = None
    nominee_pan_number: str | None = None
    nominee_aadhaar_front_url: str | None = None
    nominee_aadhaar_back_url: str | None = None
    nominee_pan_last4: str | None = None
    membership_fee: Decimal
    registration_shares: InitialRegistrationSharesOut | None = None
    total_due: Decimal
    payment_status: str
    registered_by: RegisteredByOut | None
    workflow_audit: MemberRegistrationWorkflowAuditOut = Field(
        default_factory=MemberRegistrationWorkflowAuditOut
    )
    created_at: datetime


class CashierReceiptDecision(BaseModel):
    status: Literal["received", "not_received"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_not_received(self) -> Self:
        if self.status == "not_received" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when cash was not received")
        return self


class CashAccountantDecision(BaseModel):
    status: Literal["approved", "not_approved"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_note_when_not_approved(self) -> Self:
        if self.status == "not_approved" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when cash is not approved")
        return self


class MemberApplicationApprovalDecision(BaseModel):
    status: Literal["approved", "rejected"]
    note: str | None = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def require_rejection_note(self) -> Self:
        if self.status == "rejected" and not (self.note and self.note.strip()):
            raise ValueError("A note is required when rejecting membership")
        return self


class MemberApplicationApprovalOut(BaseModel):
    application_code: str
    member_code: str | None
    application_status: str
    rejection_reason: str | None
    approved_by_name: str | None = None
    approved_by_role: str | None = None
    approved_at: datetime | None = None
    registration_shares: InitialRegistrationSharesOut | None = None
    total_due: Decimal
    workflow_audit: MemberRegistrationWorkflowAuditOut = Field(
        default_factory=MemberRegistrationWorkflowAuditOut
    )


class PendingManagerApprovalOut(BaseModel):
    application_code: str
    full_name: str
    date_of_birth: date | None
    phone: str
    email: str | None
    address: str
    aadhaar_number: str
    aadhaar_last4: str
    pan_number: str | None = None
    pan_last4: str | None = None
    aadhaar_front_url: str
    aadhaar_back_url: str
    member_photo_url: str | None = None
    member_signature_url: str | None = None
    payment_transaction_id: str | None
    payment_screenshot_url: str | None = None
    membership_fee: Decimal
    registration_shares: InitialRegistrationSharesOut | None = None
    total_due: Decimal
    payment_method: str
    nominee_name: str | None = None
    nominee_relationship: str | None = None
    nominee_phone: str | None = None
    nominee_date_of_birth: date | None = None
    nominee_aadhaar_number: str | None = None
    nominee_aadhaar_last4: str | None = None
    nominee_pan_number: str | None = None
    nominee_aadhaar_front_url: str | None = None
    nominee_aadhaar_back_url: str | None = None
    nominee_pan_last4: str | None = None
    registered_by: RegisteredByOut | None
    workflow_audit: MemberRegistrationWorkflowAuditOut = Field(
        default_factory=MemberRegistrationWorkflowAuditOut
    )
    created_at: datetime


class ApprovedMemberOut(BaseModel):
    application_code: str
    member_code: str | None
    full_name: str
    phone: str
    branch_code: str
    branch_name: str
    district_code: str | None
    district_name: str | None
    state_code: str | None
    state_name: str | None
    payment_method: str
    payment_status: str
    membership_fee: Decimal
    registration_shares: InitialRegistrationSharesOut | None = None
    total_due: Decimal
    registered_by: RegisteredByOut | None
    approved_at: datetime | None
    created_at: datetime
    date_of_birth: date | None = None
    email: str | None = None
    address: str | None = None
    aadhaar_last4: str | None = None
    aadhaar_front_url: str | None = None
    aadhaar_back_url: str | None = None
    member_photo_url: str | None = None
    member_signature_url: str | None = None
    payment_transaction_id: str | None = None
    payment_screenshot_url: str | None = None
    nominee_name: str | None = None
    nominee_relationship: str | None = None
    nominee_phone: str | None = None
    nominee_date_of_birth: date | None = None
    nominee_aadhaar_last4: str | None = None
    nominee_aadhaar_front_url: str | None = None
    nominee_aadhaar_back_url: str | None = None
    nominee_pan_last4: str | None = None
    referral_code: str | None = None
    referral_person_name: str | None = None
    approved_by_name: str | None = None
    approved_by_role: str | None = None
    workflow_audit: MemberRegistrationWorkflowAuditOut = Field(
        default_factory=MemberRegistrationWorkflowAuditOut
    )
