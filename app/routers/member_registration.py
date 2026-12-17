from typing import Annotated
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.models.user import User
from app.schemas.member_registration import (
    ApprovedMemberOut,
    MemberApplicationApprovalDecision,
    MemberApplicationApprovalOut,
    MemberApplicationSubmission,
    MemberApplicationSubmissionOut,
    ReferralCodeOut,
    CashAccountantDecision,
    CashierReceiptDecision,
    PaymentVerificationDecision,
    PaymentVerificationOut,
    PendingCashApplicationOut,
    PendingManagerApprovalOut,
    PendingPaymentApplicationOut,
    RegistrationOfficeOptionsOut,
)
from app.services import member_registration_service, office_service

router = APIRouter()

@router.get(
    "/member-registration/office-options",
    response_model=RegistrationOfficeOptionsOut,
    tags=["Member Registration - Shared Staff APIs"],
)
def get_member_registration_office_options(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return office_service.get_member_registration_office_options(db, user)


@router.post(
    "/member-registration/applications",
    response_model=MemberApplicationSubmissionOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Member Registration - Shared Staff APIs"],
    summary="Submit a member registration application",
    description=(
        "The member must be at least 18 years old. Aadhaar, member photo, signature, "
        "and nominee Aadhaar images are required. Nominee name, relationship, date "
        "of birth, phone, and Aadhaar number are required; nominee PAN is optional. "
        "For online payment, also provide a transaction ID and payment screenshot."
    ),
)
async def submit_member_application(
    full_name: Annotated[str, Form(min_length=2, max_length=150)],
    phone: Annotated[str, Form(min_length=7, max_length=16)],
    address: Annotated[str, Form(min_length=5, max_length=2000)],
    aadhaar_number: Annotated[str, Form(pattern=r"^\d{12}$")],
    aadhaar_front: Annotated[
        UploadFile,
        File(description="Member Aadhaar front image"),
    ],
    aadhaar_back: Annotated[
        UploadFile,
        File(description="Member Aadhaar back image"),
    ],
    date_of_birth: Annotated[
        str,
        Form(max_length=10, description="YYYY-MM-DD; member must be at least 18"),
    ],
    member_photo: Annotated[
        UploadFile,
        File(description="Member passport-size photo; PNG, JPEG, or WebP, max 5 MB"),
    ],
    member_signature: Annotated[
        UploadFile,
        File(description="Member signature image; PNG, JPEG, or WebP, max 5 MB"),
    ],
    nominee_name: Annotated[str, Form(min_length=2, max_length=150)],
    nominee_relationship: Annotated[str, Form(min_length=1, max_length=60)],
    nominee_date_of_birth: Annotated[
        str,
        Form(max_length=10, description="Nominee date of birth in YYYY-MM-DD format"),
    ],
    nominee_phone: Annotated[str, Form(min_length=7, max_length=16)],
    nominee_aadhaar_number: Annotated[str, Form(pattern=r"^\d{12}$")],
    nominee_aadhaar_front: Annotated[
        UploadFile,
        File(description="Nominee Aadhaar front image; PNG, JPEG, or WebP, max 5 MB"),
    ],
    nominee_aadhaar_back: Annotated[
        UploadFile,
        File(description="Nominee Aadhaar back image; PNG, JPEG, or WebP, max 5 MB"),
    ],
    payment_method: Annotated[Literal["online", "cash"], Form()] = "online",
    payment_transaction_id: Annotated[str | None, Form(min_length=3, max_length=120)] = None,
    payment_screenshot: Annotated[UploadFile | None, File()] = None,
    email: Annotated[str | None, Form(max_length=254)] = None,
    pan_number: Annotated[str | None, Form(max_length=10)] = None,
    nominee_pan_number: Annotated[str | None, Form(max_length=10)] = None,
    referral_code: Annotated[str | None, Form(min_length=4, max_length=20)] = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    try:
        data = MemberApplicationSubmission.model_validate(
            {
                "full_name": full_name,
                "payment_method": payment_method,
                "date_of_birth": date_of_birth,
                "phone": phone,
                "email": email,
                "address": address,
                "aadhaar_number": aadhaar_number,
                "pan_number": pan_number,
                "nominee_name": nominee_name,
                "nominee_relationship": nominee_relationship,
                "nominee_date_of_birth": nominee_date_of_birth,
                "nominee_phone": nominee_phone,
                "nominee_aadhaar_number": nominee_aadhaar_number,
                "nominee_pan_number": nominee_pan_number,
                "referral_code": referral_code,
                "payment_transaction_id": payment_transaction_id,
            }
        )
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc

    return await member_registration_service.submit_member_application(
        db,
        data,
        aadhaar_front,
        aadhaar_back,
        member_photo,
        member_signature,
        nominee_aadhaar_front,
        nominee_aadhaar_back,
        payment_screenshot,
        submitted_by=user,
    )


@router.post(
    "/member-registration/referral-code",
    response_model=ReferralCodeOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Staff - Referral APIs"],
)
def create_my_referral_code(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return member_registration_service.create_referral_code(db, user)


@router.get(
    "/member-registration/referral-code",
    response_model=ReferralCodeOut,
    tags=["Staff - Referral APIs"],
)
def get_my_referral_code(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return member_registration_service.get_referral_code(db, user)


@router.get(
    "/member-registration/referral-codes/{referral_code}",
    response_model=ReferralCodeOut,
    tags=["Staff - Referral APIs"],
)
def get_referral_person(
    referral_code: str,
    db: Session = Depends(get_db),
    _=Depends(get_current_user),
):
    return member_registration_service.get_referral_person(db, referral_code)


@router.get(
    "/accountant/member-registration/applications/pending-payment",
    response_model=list[PendingPaymentApplicationOut],
    response_model_exclude_none=True,
    tags=["Branch Accountant - Payment Review APIs"],
)
async def list_pending_payment_applications(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await member_registration_service.list_pending_payment_applications(
        db,
        user,
    )


@router.patch(
    "/accountant/member-registration/applications/{application_code}/payment",
    response_model=PaymentVerificationOut,
    tags=["Branch Accountant - Payment Review APIs"],
)
def verify_member_application_payment(
    application_code: str,
    data: PaymentVerificationDecision,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return member_registration_service.verify_member_application_payment(
        db,
        application_code,
        data,
        reviewer=user,
    )


@router.patch(
    "/accountant/member-registration/applications/{application_code}/forward-to-district",
    response_model=PaymentVerificationOut,
    tags=["Branch Accountant - Payment Review APIs"],
)
def forward_member_application_to_district(
    application_code: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return member_registration_service.forward_member_application_to_district(
        db,
        application_code,
        accountant=user,
    )


@router.get(
    "/district-accountant/member-registration/applications/pending-payment",
    response_model=list[PendingPaymentApplicationOut],
    response_model_exclude_none=True,
    tags=["District Accountant - Online Payment APIs"],
)
async def list_district_pending_payment_applications(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await member_registration_service.list_district_pending_payment_applications(
        db,
        district_accountant=user,
    )


@router.patch(
    "/district-accountant/member-registration/applications/{application_code}/payment",
    response_model=PaymentVerificationOut,
    tags=["District Accountant - Online Payment APIs"],
)
def verify_member_application_payment_as_district(
    application_code: str,
    data: PaymentVerificationDecision,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return member_registration_service.verify_member_application_payment_as_district(
        db,
        application_code,
        data,
        district_accountant=user,
    )


@router.patch(
    "/accountant/member-registration/applications/{application_code}/forward-to-manager",
    response_model=PaymentVerificationOut,
    tags=["Branch Accountant - Payment Review APIs"],
)
def forward_district_credited_application_to_manager(
    application_code: str,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return member_registration_service.forward_district_credited_application_to_manager(
        db,
        application_code,
        accountant=user,
    )


@router.get(
    "/branch-manager/member-registration/applications/pending-approval",
    response_model=list[PendingManagerApprovalOut],
    response_model_exclude_none=True,
    tags=["Branch Manager - Final Approval APIs"],
)
async def list_branch_manager_pending_applications(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await member_registration_service.list_branch_manager_pending_applications(
        db,
        manager=user,
    )


@router.patch(
    "/branch-manager/member-registration/applications/{application_code}/decision",
    response_model=MemberApplicationApprovalOut,
    tags=["Branch Manager - Final Approval APIs"],
)
def decide_member_application(
    application_code: str,
    data: MemberApplicationApprovalDecision,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return member_registration_service.decide_member_application(
        db,
        application_code,
        data,
        manager=user,
    )


@router.get(
    "/member-registration/applications/approved",
    response_model=list[ApprovedMemberOut],
    response_model_exclude_none=True,
    tags=["Approved Member Directory APIs"],
)
async def list_approved_member_applications(
    branch_code: Annotated[str | None, Query(max_length=30)] = None,
    db: Session = Depends(get_db),
    user: User = Depends(
        require_roles(
            "CASHIER",
            "BRANCH_ACCOUNTANT",
            "BRANCH_MANAGER",
            "DISTRICT_ACCOUNTANT",
            "DISTRICT_MANAGER",
            "STATE_ACCOUNTANT",
            "STATE_MANAGER",
            "STATE_COORDINATOR",
        )
    ),
):
    return await member_registration_service.list_approved_member_applications(
        db,
        user,
        branch_code=branch_code,
    )


@router.get(
    "/cashier/member-registration/applications/pending-cash",
    response_model=list[PendingCashApplicationOut],
    response_model_exclude_none=True,
    tags=["Cashier - Cash Receipt APIs"],
)
async def list_pending_cashier_applications(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("CASHIER")),
):
    return await member_registration_service.list_pending_cashier_applications(db, user)


@router.patch(
    "/cashier/member-registration/applications/{application_code}/cash-receipt",
    response_model=PaymentVerificationOut,
    tags=["Cashier - Cash Receipt APIs"],
)
def verify_member_application_cash_receipt(
    application_code: str,
    data: CashierReceiptDecision,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("CASHIER")),
):
    return member_registration_service.verify_member_application_cash_receipt(
        db,
        application_code,
        data,
        cashier=user,
    )


@router.get(
    "/accountant/member-registration/applications/pending-cash",
    response_model=list[PendingCashApplicationOut],
    response_model_exclude_none=True,
    tags=["Branch Accountant - Payment Review APIs"],
)
async def list_pending_cash_accountant_applications(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await member_registration_service.list_pending_cash_accountant_applications(
        db,
        user,
    )


@router.patch(
    "/accountant/member-registration/applications/{application_code}/cash-approval",
    response_model=PaymentVerificationOut,
    tags=["Branch Accountant - Payment Review APIs"],
)
def verify_member_application_cash(
    application_code: str,
    data: CashAccountantDecision,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return member_registration_service.verify_member_application_cash(
        db,
        application_code,
        data,
        accountant=user,
    )
