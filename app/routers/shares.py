import logging
from datetime import datetime
from decimal import Decimal
from secrets import token_hex

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Form,
    File,
    UploadFile,
)
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles

from app.models.share import Share
from app.models.share_setting import ShareSetting
from app.models.share_workflow import ShareWorkflowReview
from app.models.user import User
from app.models.member_application import MemberApplication

from app.schemas.share import (
    ShareCashAccountantDecision,
    ShareCashReceiptDecision,
    ShareManagerDecision,
    ShareResponse,
    ShareWorkflowOut,
)
from app.services import share_workflow_service

from app.services.object_storage_service import (
    upload_image,
    create_private_download_url,
    delete_private_objects,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/shares",
    tags=["Shares"],
)


# -----------------------------------------
# PERMITTED BANK STAFF ROLES
# SUPER_ADMIN IS ALLOWED AUTOMATICALLY
# -----------------------------------------

SHARE_STAFF_ROLES = (
    "CEO",
    "GM",
    "FINANCE_HEAD",
    "HR_HEAD",
    "IT_ADMIN",
    "INTERNAL_AUDITOR",
    "STATE_MANAGER",
    "STATE_ACCOUNTANT",
    "STATE_COORDINATOR",
    "DISTRICT_MANAGER",
    "FIELD_OFFICER",
    "DISTRICT_ACCOUNTANT",
    "BRANCH_MANAGER",
    "CASHIER",
    "BRANCH_ACCOUNTANT",
    "MEMBER_SERVICE",
    "SHOP_MANAGER",
    "SALES_STAFF",
    "BILLING_OPERATOR",
    "WAREHOUSE_MANAGER",
    "STOCK_ASSISTANT",
    "QUALITY_INSPECTOR",
    "AGRICULTURE_OFFICER",
    "FIELD_ASSISTANT",
    "FLOOR_MANAGER",
    "COLLECTION_AGENT",
)


# -----------------------------------------
# SAFE DELETE FROM DIGITALOCEAN SPACES
# -----------------------------------------

async def safe_delete_payment_proof(object_key: str | None):

    if not object_key:
        return

    try:
        await delete_private_objects([object_key])

    except Exception:
        logger.exception(
            "Could not delete payment proof: %s",
            object_key,
        )


# -----------------------------------------
# GET ACTIVE SHARE AMOUNT
# -----------------------------------------

def get_active_share_setting(db: Session):

    setting = (
        db.query(ShareSetting)
        .filter(ShareSetting.is_active.is_(True))
        .first()
    )

    if not setting:
        raise HTTPException(
            status_code=400,
            detail="Active share setting not found",
        )

    return setting


# -----------------------------------------
# GET APPROVED MEMBER
# -----------------------------------------

def get_approved_member(
    member_application_id: int,
    db: Session,
):

    member = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.id == member_application_id,
            func.lower(MemberApplication.application_status) == "approved",
        )
        .first()
    )

    if not member:
        raise HTTPException(
            status_code=404,
            detail="Approved member application not found",
        )

    if not member.member_code:
        raise HTTPException(
            status_code=400,
            detail="Member code is not assigned to this member",
        )

    return member


# -----------------------------------------
# VALIDATE REFERRAL CODE
# Must belong to an approved member
# -----------------------------------------

def validate_referral_code(
    referral_code: str | None,
    db: Session,
    member_application_id: int | None = None,
):

    if referral_code is None:
        return None

    referral_code = referral_code.strip()

    if not referral_code:
        return None

    referrer = (
        db.query(MemberApplication)
        .filter(
            func.upper(func.trim(MemberApplication.referral_code))
            == referral_code.upper(),
            func.lower(MemberApplication.application_status) == "approved",
        )
        .first()
    )

    if not referrer:
        raise HTTPException(
            status_code=400,
            detail=(
                "Invalid referral code. No approved member "
                "found with this referral code."
            ),
        )

    if (
        member_application_id is not None
        and referrer.id == member_application_id
    ):
        raise HTTPException(
            status_code=400,
            detail="A member cannot use their own referral code.",
        )

    return referrer.referral_code


# -----------------------------------------
# VALIDATE TRANSACTION ID
# Prevent reuse across share submissions
# Case-insensitive comparison
# Ignores leading/trailing spaces
# -----------------------------------------

def validate_transaction_id(
    transaction_id: str | None,
    db: Session,
    exclude_share_id: int | None = None,
):

    if transaction_id is None:
        raise HTTPException(
            status_code=400,
            detail="Transaction ID is required for online payment",
        )

    transaction_id = transaction_id.strip()

    if not transaction_id:
        raise HTTPException(
            status_code=400,
            detail="Transaction ID cannot be empty",
        )

    query = (
        db.query(Share)
        .filter(
            Share.transaction_id.isnot(None),
            func.lower(func.trim(Share.transaction_id))
            == transaction_id.lower(),
        )
    )

    # When editing, exclude the current share record
    if exclude_share_id is not None:
        query = query.filter(
            Share.id != exclude_share_id
        )

    existing_transaction = query.first()

    if existing_transaction:
        raise HTTPException(
            status_code=409,
            detail="This transaction ID has already been used.",
        )

    return transaction_id


# -----------------------------------------
# CREATE / SUBMIT SHARE
# All permitted bank staff can submit
#
# ONLINE:
#   transaction_id required and must be unique
#   payment_proof required
#
# CASH:
#   transaction_id not required
#   payment_proof not required
# -----------------------------------------

@router.post("/", response_model=ShareResponse)
async def submit_share(
    member_application_id: int = Form(...),
    number_of_shares: int = Form(...),
    payment_method: str = Form(...),
    referral_code: str | None = Form(None),
    transaction_id: str | None = Form(None),
    payment_proof: UploadFile | None = File(None),

    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    # Validate number of shares
    if number_of_shares <= 0:
        raise HTTPException(
            status_code=400,
            detail="Number of shares must be greater than zero",
        )

    # Normalize payment method
    payment_method = payment_method.strip().upper()

    if payment_method not in ["ONLINE", "CASH"]:
        raise HTTPException(
            status_code=400,
            detail="Payment method must be ONLINE or CASH",
        )

    # -------------------------------------
    # ONLINE PAYMENT VALIDATION
    # -------------------------------------

    if payment_method == "ONLINE":

        # Check transaction ID and prevent duplicate use
        transaction_id = validate_transaction_id(
            transaction_id=transaction_id,
            db=db,
        )

        if payment_proof is None:
            raise HTTPException(
                status_code=400,
                detail="Payment proof is required for online payment",
            )

    else:
        # CASH payment
        transaction_id = None

        if payment_proof is not None:
            raise HTTPException(
                status_code=400,
                detail="Payment proof is only accepted for online payments",
            )

    # -------------------------------------
    # GET APPROVED MEMBER
    # -------------------------------------

    member = get_approved_member(
        member_application_id=member_application_id,
        db=db,
    )

    # -------------------------------------
    # VALIDATE REFERRAL CODE
    # -------------------------------------

    valid_referral_code = validate_referral_code(
        referral_code=referral_code,
        db=db,
        member_application_id=member.id,
    )

    # -------------------------------------
    # GET ACTIVE SHARE SETTING
    # -------------------------------------

    setting = get_active_share_setting(db)

    share_amount = Decimal(str(setting.share_amount))
    total_amount = share_amount * number_of_shares

    # -------------------------------------
    # UPLOAD PAYMENT PROOF TO SPACES
    # PRIVATE STORAGE
    # -------------------------------------

    payment_proof_key = None

    if payment_method == "ONLINE" and payment_proof:

        payment_proof_key, _ = await upload_image(
            file=payment_proof,
            key_prefix="share_payment_proofs",
            is_public=False,
        )

    # -------------------------------------
    # CREATE SHARE
    # -------------------------------------

    share = Share(
        member_application_id=member.id,
        member_code=member.member_code,

        share_number=f"SHR-{token_hex(6).upper()}",

        number_of_shares=number_of_shares,

        share_amount=share_amount,
        total_amount=total_amount,

        payment_method=payment_method,

        transaction_id=transaction_id,
        payment_proof=payment_proof_key,

        referral_code=valid_referral_code,

        status="PENDING",
        source_type="purchase",

        submitted_by=current_user.id,
    )

    try:
        db.add(share)
        db.flush()
        db.add(
            ShareWorkflowReview(
                share_id=share.id,
                stage="submission",
                decision="submitted",
                reviewed_by_user_id=current_user.id,
                reviewed_at=datetime.utcnow(),
            )
        )
        db.commit()
        db.refresh(share)

    except Exception:
        db.rollback()

        # Remove uploaded file if database save fails
        await safe_delete_payment_proof(payment_proof_key)

        raise

    return share


# -----------------------------------------
# GET SHARES SUBMITTED BY CURRENT STAFF
# -----------------------------------------

@router.get("/", response_model=list[ShareResponse])
def get_my_submitted_shares(
    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    return (
        db.query(Share)
        .filter(
            Share.submitted_by == current_user.id
        )
        .order_by(Share.id.desc())
        .all()
    )


@router.get(
    "/staff/pending",
    response_model=list[ShareWorkflowOut],
    tags=["Share Cash Workflow APIs"],
    summary="List pending share purchases submitted by this staff member",
)
def list_staff_pending_shares(
    current_user: User = Depends(require_roles(*SHARE_STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    return share_workflow_service.list_staff_pending_shares(db, current_user)


@router.get(
    "/staff/approved",
    response_model=list[ShareWorkflowOut],
    tags=["Share Cash Workflow APIs"],
    summary="List approved share purchases submitted by this staff member",
)
def list_staff_approved_shares(
    current_user: User = Depends(require_roles(*SHARE_STAFF_ROLES)),
    db: Session = Depends(get_db),
):
    return share_workflow_service.list_staff_approved_shares(db, current_user)


@router.get(
    "/cashier/pending-cash",
    response_model=list[ShareWorkflowOut],
    tags=["Share Cash Workflow APIs"],
    summary="List cash share purchases awaiting Cashier receipt verification",
)
def list_cashier_pending_shares(
    cashier: User = Depends(require_roles("CASHIER")),
    db: Session = Depends(get_db),
):
    return share_workflow_service.list_cashier_pending_shares(db, cashier)


@router.patch(
    "/cashier/{share_id}/cash-receipt",
    response_model=ShareWorkflowOut,
    tags=["Share Cash Workflow APIs"],
    summary="Record Cashier receipt of cash for a share purchase",
)
def review_share_cash_receipt(
    share_id: int,
    data: ShareCashReceiptDecision,
    cashier: User = Depends(require_roles("CASHIER")),
    db: Session = Depends(get_db),
):
    return share_workflow_service.review_share_cash_receipt(
        db,
        share_id,
        data,
        cashier,
    )


@router.get(
    "/accountant/pending-cash",
    response_model=list[ShareWorkflowOut],
    tags=["Share Cash Workflow APIs"],
    summary="List cash share purchases awaiting Branch Accountant verification",
)
def list_accountant_pending_cash_shares(
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
    db: Session = Depends(get_db),
):
    return share_workflow_service.list_accountant_pending_cash_shares(db, accountant)


@router.patch(
    "/accountant/{share_id}/cash-credit",
    response_model=ShareWorkflowOut,
    tags=["Share Cash Workflow APIs"],
    summary="Verify cash credit for a share purchase",
)
def review_share_cash_as_accountant(
    share_id: int,
    data: ShareCashAccountantDecision,
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
    db: Session = Depends(get_db),
):
    return share_workflow_service.review_share_cash_as_accountant(
        db,
        share_id,
        data,
        accountant,
    )


@router.patch(
    "/accountant/{share_id}/forward-to-manager",
    response_model=ShareWorkflowOut,
    tags=["Share Cash Workflow APIs"],
    summary="Forward credited cash share purchase to Branch Manager",
)
def forward_cash_share_to_manager(
    share_id: int,
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
    db: Session = Depends(get_db),
):
    return share_workflow_service.forward_cash_share_to_manager(
        db,
        share_id,
        accountant,
    )


@router.get(
    "/branch-manager/pending-approval",
    response_model=list[ShareWorkflowOut],
    tags=["Share Cash Workflow APIs"],
    summary="List cash share purchases awaiting Branch Manager approval",
)
def list_manager_pending_shares(
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
    db: Session = Depends(get_db),
):
    return share_workflow_service.list_manager_pending_shares(db, manager)


@router.patch(
    "/branch-manager/{share_id}/decision",
    response_model=ShareWorkflowOut,
    tags=["Share Cash Workflow APIs"],
    summary="Approve or reject a cash share purchase",
)
def decide_share_purchase(
    share_id: int,
    data: ShareManagerDecision,
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
    db: Session = Depends(get_db),
):
    return share_workflow_service.decide_share_purchase(
        db,
        share_id,
        data,
        manager,
    )


# -----------------------------------------
# GET ALL SHARES FOR A MEMBER
# -----------------------------------------

@router.get(
    "/member/{member_application_id}",
    response_model=list[ShareResponse],
)
def get_member_shares(
    member_application_id: int,
    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    member = get_approved_member(
        member_application_id=member_application_id,
        db=db,
    )

    return (
        db.query(Share)
        .filter(
            Share.member_application_id == member.id
        )
        .order_by(Share.id.desc())
        .all()
    )


# -----------------------------------------
# GET APPROVED MEMBERS FOR SHARE SUBMISSION
# Used to select a member before purchasing shares
# -----------------------------------------

@router.get("/members/approved")
def get_approved_members_for_share(
    search: str | None = None,
    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):
    query = (
        db.query(MemberApplication)
        .filter(
            func.lower(MemberApplication.application_status) == "approved"
        )
    )

    # Optional search by member code, name or application code
    if search:
        search_value = f"%{search.strip()}%"

        query = query.filter(
            (
                MemberApplication.member_code.ilike(search_value)
            ) |
            (
                MemberApplication.full_name.ilike(search_value)
            ) |
            (
                MemberApplication.application_code.ilike(search_value)
            )
        )

    members = (
        query
        .order_by(MemberApplication.id.desc())
        .all()
    )

    return [
        {
            "member_application_id": member.id,
            "member_code": member.member_code,
            "full_name": member.full_name,
            "application_code": member.application_code,
            "referral_code": member.referral_code,
        }
        for member in members
        if member.member_code
    ]

# -----------------------------------------
# GET SINGLE SHARE
# Only submitting staff can access
# -----------------------------------------

@router.get("/{share_id}", response_model=ShareResponse)
def get_share(
    share_id: int,
    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    share = (
        db.query(Share)
        .filter(
            Share.id == share_id,
            Share.submitted_by == current_user.id,
        )
        .first()
    )

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found",
        )

    return share


# -----------------------------------------
# VIEW / DOWNLOAD PAYMENT PROOF
# PRIVATE SPACES OBJECT
# TEMPORARY URL: 5 MINUTES
# -----------------------------------------

@router.get("/{share_id}/payment-proof")
async def get_share_payment_proof(
    share_id: int,
    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    share = (
        db.query(Share)
        .filter(
            Share.id == share_id,
            Share.submitted_by == current_user.id,
        )
        .first()
    )

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found",
        )

    if not share.payment_proof:
        raise HTTPException(
            status_code=404,
            detail="Payment proof not found",
        )

    download_url = await create_private_download_url(
        share.payment_proof,
        expires_in=300,
    )

    return {
        "share_id": share.id,
        "transaction_id": share.transaction_id,
        "payment_proof_url": download_url,
        "expires_in": 300,
    }


# -----------------------------------------
# UPDATE PENDING SHARE
# Uses multipart/form-data
# Can replace payment proof
# Can change ONLINE / CASH
# Validates duplicate transaction IDs
# -----------------------------------------

@router.put("/{share_id}", response_model=ShareResponse)
async def update_share(
    share_id: int,

    number_of_shares: int | None = Form(None),
    payment_method: str | None = Form(None),
    referral_code: str | None = Form(None),
    transaction_id: str | None = Form(None),
    payment_proof: UploadFile | None = File(None),

    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    share = (
        db.query(Share)
        .filter(
            Share.id == share_id,
            Share.submitted_by == current_user.id,
        )
        .first()
    )

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found",
        )

    if share.status != "PENDING":
        raise HTTPException(
            status_code=400,
            detail="Only pending shares can be updated",
        )
    if share.source_type != "purchase":
        raise HTTPException(
            status_code=409,
            detail="Registration shares cannot be changed through the share-purchase API",
        )
    reviews = (
        db.query(ShareWorkflowReview)
        .filter(ShareWorkflowReview.share_id == share.id)
        .all()
    )
    if any(review.stage != "submission" for review in reviews):
        raise HTTPException(
            status_code=409,
            detail="Share cannot be updated after payment review has started",
        )

    # -------------------------------------
    # DETERMINE FINAL PAYMENT METHOD
    # -------------------------------------

    final_payment_method = (
        payment_method.strip().upper()
        if payment_method is not None
        else share.payment_method
    )

    if final_payment_method not in ["ONLINE", "CASH"]:
        raise HTTPException(
            status_code=400,
            detail="Payment method must be ONLINE or CASH",
        )

    # -------------------------------------
    # VALIDATE NUMBER OF SHARES
    # -------------------------------------

    if number_of_shares is not None and number_of_shares <= 0:
        raise HTTPException(
            status_code=400,
            detail="Number of shares must be greater than zero",
        )

    # -------------------------------------
    # VALIDATE REFERRAL CODE
    # -------------------------------------

    new_referral_code = share.referral_code

    if referral_code is not None:

        new_referral_code = validate_referral_code(
            referral_code=referral_code,
            db=db,
            member_application_id=share.member_application_id,
        )

    # -------------------------------------
    # PREPARE PAYMENT DETAILS
    # Validate before uploading a replacement
    # -------------------------------------

    final_transaction_id = None

    if final_payment_method == "ONLINE":

        final_transaction_id = (
            transaction_id
            if transaction_id is not None
            else share.transaction_id
        )

        # Check duplicate transaction ID.
        # Exclude this share because it may retain its own ID.
        final_transaction_id = validate_transaction_id(
            transaction_id=final_transaction_id,
            db=db,
            exclude_share_id=share.id,
        )

        if payment_proof is None and not share.payment_proof:
            raise HTTPException(
                status_code=400,
                detail="Payment proof is required for online payment",
            )

    else:
        if payment_proof is not None:
            raise HTTPException(
                status_code=400,
                detail="Payment proof is only accepted for online payments",
            )

    # -------------------------------------
    # GET ACTIVE SETTING IF SHARE COUNT CHANGES
    # -------------------------------------

    setting = None

    if number_of_shares is not None:
        setting = get_active_share_setting(db)

    # -------------------------------------
    # UPLOAD REPLACEMENT PAYMENT PROOF
    # -------------------------------------

    old_payment_proof = share.payment_proof
    new_payment_proof_key = None

    if final_payment_method == "ONLINE" and payment_proof is not None:

        new_payment_proof_key, _ = await upload_image(
            file=payment_proof,
            key_prefix="share_payment_proofs",
            is_public=False,
        )

    # -------------------------------------
    # APPLY UPDATES
    # -------------------------------------

    share.referral_code = new_referral_code

    if number_of_shares is not None:

        share.number_of_shares = number_of_shares
        share.share_amount = Decimal(str(setting.share_amount))
        share.total_amount = (
            share.share_amount * number_of_shares
        )

    if final_payment_method == "ONLINE":

        share.transaction_id = final_transaction_id

        if new_payment_proof_key:
            share.payment_proof = new_payment_proof_key

    else:
        share.transaction_id = None
        share.payment_proof = None

    share.payment_method = final_payment_method

    # -------------------------------------
    # SAVE DATABASE CHANGES
    # -------------------------------------

    try:
        db.commit()
        db.refresh(share)

    except Exception:
        db.rollback()

        # Remove newly uploaded file if DB update fails
        await safe_delete_payment_proof(new_payment_proof_key)

        raise

    # Delete old proof only after DB commit succeeds
    if (
        old_payment_proof
        and old_payment_proof != share.payment_proof
    ):
        await safe_delete_payment_proof(old_payment_proof)

    return share


# -----------------------------------------
# DELETE PENDING SHARE
# -----------------------------------------

@router.delete("/{share_id}")
async def delete_share(
    share_id: int,

    current_user: User = Depends(
        require_roles(*SHARE_STAFF_ROLES)
    ),
    db: Session = Depends(get_db),
):

    share = (
        db.query(Share)
        .filter(
            Share.id == share_id,
            Share.submitted_by == current_user.id,
        )
        .first()
    )

    if not share:
        raise HTTPException(
            status_code=404,
            detail="Share not found",
        )

    if share.status != "PENDING":
        raise HTTPException(
            status_code=400,
            detail="Only pending shares can be deleted",
        )
    if share.source_type != "purchase":
        raise HTTPException(
            status_code=409,
            detail="Registration shares cannot be deleted through the share-purchase API",
        )
    reviews = (
        db.query(ShareWorkflowReview)
        .filter(ShareWorkflowReview.share_id == share.id)
        .all()
    )
    if any(review.stage != "submission" for review in reviews):
        raise HTTPException(
            status_code=409,
            detail="Share cannot be deleted after payment review has started",
        )

    payment_proof_key = share.payment_proof

    try:
        db.query(ShareWorkflowReview).filter(
            ShareWorkflowReview.share_id == share.id
        ).delete(synchronize_session=False)
        db.delete(share)
        db.commit()

    except Exception:
        db.rollback()
        raise

    # Delete proof from Spaces after successful DB deletion
    await safe_delete_payment_proof(payment_proof_key)

    return {
        "message": "Share deleted successfully",
    }
