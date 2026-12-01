from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.member_registration import (
    MemberApplicationSubmission,
    MemberApplicationSubmissionOut,
    RegistrationOfficeOptionsOut,
)
from app.services import member_registration_service, office_service

router = APIRouter()


@router.get(
    "/member-registration/office-options",
    response_model=RegistrationOfficeOptionsOut,
    tags=["Member Registration APIs"],
    summary="Get the logged-in staff member's branch selector options",
    description=(
        "**Allowed roles:** COLLECTION_AGENT, MEMBER_SERVICE, SUPER_ADMIN. "
        "Returns only the assigned branch and its state/district."
    ),
)
def get_member_registration_office_options(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("COLLECTION_AGENT", "MEMBER_SERVICE")),
):
    return office_service.get_member_registration_office_options(db, user)


@router.post(
    "/member-registration/applications",
    response_model=MemberApplicationSubmissionOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Member Registration APIs"],
    summary="Submit a member registration application",
    description=(
        "**Allowed roles:** COLLECTION_AGENT, MEMBER_SERVICE, SUPER_ADMIN. "
        "The application is tied to the staff member's assigned branch and starts "
        "pending payment verification. Do not send a password; member login is "
        "created only after later approval."
    ),
)
async def submit_member_application(
    data: Annotated[MemberApplicationSubmission, Form()],
    aadhaar_front: Annotated[UploadFile, File()],
    aadhaar_back: Annotated[UploadFile, File()],
    payment_screenshot: Annotated[UploadFile, File()],
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("COLLECTION_AGENT", "MEMBER_SERVICE")),
):
    return await member_registration_service.submit_member_application(
        db,
        data,
        aadhaar_front,
        aadhaar_back,
        payment_screenshot,
        submitted_by=user,
    )
