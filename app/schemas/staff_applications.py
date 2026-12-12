from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel

from app.schemas.super_admin_directory import SuperAdminApprovedShareOut
from app.schemas.member_registration import (
    InitialRegistrationSharesOut,
    MemberRegistrationWorkflowAuditOut,
    WorkflowActorOut,
)
from app.schemas.share import ShareWorkflowAuditOut


class ApprovedSharesListOut(BaseModel):
    items: list["ApprovedShareOut"]
    total: int
    total_share_count: int
    total_share_amount: Decimal
    limit: int
    offset: int


class ApprovedShareOut(SuperAdminApprovedShareOut):
    workflow_audit: list[ShareWorkflowAuditOut]


class StaffMemberApplicationOut(BaseModel):
    application_code: str
    member_code: str | None
    full_name: str
    phone: str
    branch_code: str
    branch_name: str
    payment_method: str
    payment_status: str
    membership_fee: Decimal
    registration_shares: InitialRegistrationSharesOut | None = None
    total_due: Decimal
    application_status: str
    submitted_by: WorkflowActorOut
    workflow_audit: MemberRegistrationWorkflowAuditOut
    created_at: datetime
    approved_at: datetime | None
