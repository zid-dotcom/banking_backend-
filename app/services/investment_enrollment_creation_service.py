import logging
from datetime import datetime
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.investment_enrollment import (
    InvestmentEnrollment,
    InvestmentEnrollmentReview,
)
from app.models.investment_scheme import InvestmentScheme
from app.models.member_application import MemberApplication
from app.models.user import User
from app.schemas.investment_enrollment import (
    InvestmentEnrollmentCreate,
    InvestmentEnrollmentOut,
)
from app.services.investment_enrollment_shared_service import (
    _branch_for_staff,
    _enrollment_out,
    _online_enrollment_out,
    _online_transaction_id_is_used,
    _review_rows,
    _workflow_stage,
)
from app.services.object_storage_service import delete_private_objects, upload_image

logger = logging.getLogger(__name__)


def _create_enrollment_record(
    db: Session,
    data: InvestmentEnrollmentCreate,
    staff: User,
    *,
    payment_method: str,
    payment_transaction_id: str | None = None,
    payment_proof_key: str | None = None,
) -> InvestmentEnrollment:
    branch = _branch_for_staff(db, staff)
    member_code = data.member_code.strip().upper()
    member = (
        db.query(MemberApplication)
        .filter(
            MemberApplication.member_code == member_code,
            MemberApplication.branch_office_id == branch.id,
            MemberApplication.application_status == "approved",
        )
        .first()
    )
    if member is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Approved member was not found in your branch",
        )

    scheme = (
        db.query(InvestmentScheme)
        .filter(
            InvestmentScheme.code == data.scheme_code.strip().upper(),
            InvestmentScheme.status == "active",
        )
        .first()
    )
    if scheme is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Active investment scheme not found")
    installment_amount = getattr(scheme, f"{data.payment_frequency}_amount")
    enrollment = InvestmentEnrollment(
        application_code=f"INV-ENR-{uuid4().hex.upper()}",
        member_application_id=member.id,
        scheme_id=scheme.id,
        payment_frequency=data.payment_frequency,
        installment_amount=installment_amount,
        payment_method=payment_method,
        payment_transaction_id=payment_transaction_id,
        payment_proof_key=payment_proof_key,
        branch_office_id=branch.id,
        submitted_by=staff.id,
        application_status="pending",
    )
    db.add(enrollment)
    return enrollment


def create_investment_enrollment(
    db: Session,
    data: InvestmentEnrollmentCreate,
    staff: User,
) -> InvestmentEnrollmentOut:
    if data.payment_method != "cash" or data.payment_transaction_id is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Use multipart form data with payment proof for online investment enrollment",
        )
    enrollment = _create_enrollment_record(
        db,
        data,
        staff,
        payment_method="cash",
    )
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not create investment enrollment")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not create investment enrollment",
        ) from exc
    db.refresh(enrollment)
    return _enrollment_out(db, enrollment, [])


async def create_online_investment_enrollment(
    db: Session,
    data: InvestmentEnrollmentCreate,
    staff: User,
    payment_proof: UploadFile | None,
) -> InvestmentEnrollmentOut:
    if data.payment_method != "online":
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "payment_method must be online for this online enrollment",
        )
    transaction_id = (
        data.payment_transaction_id.strip()
        if data.payment_transaction_id is not None
        else ""
    )
    if len(transaction_id) < 3:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "payment_transaction_id is required for online payment",
        )
    if payment_proof is None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Payment proof screenshot is required for online investment enrollment",
        )
    transaction_id = transaction_id.upper()
    if _online_transaction_id_is_used(db, transaction_id):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This transaction ID has already been used",
        )

    enrollment = _create_enrollment_record(
        db,
        data,
        staff,
        payment_method="online",
        payment_transaction_id=transaction_id,
    )
    payment_proof_key, _ = await upload_image(
        file=payment_proof,
        key_prefix="investment_enrollment_payment_proofs",
        is_public=False,
    )
    enrollment.payment_proof_key = payment_proof_key
    try:
        db.flush()
        db.add(
            InvestmentEnrollmentReview(
                enrollment_id=enrollment.id,
                stage="submission",
                decision="submitted",
                reviewed_by_user_id=staff.id,
                reviewed_at=datetime.utcnow(),
                note=None,
            )
        )
        db.commit()
        db.refresh(enrollment)
    except SQLAlchemyError as exc:
        db.rollback()
        await delete_private_objects([payment_proof_key])
        logger.exception("Could not create online investment enrollment")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not create online investment enrollment",
        ) from exc
    return await _online_enrollment_out(db, enrollment, _review_rows(db, enrollment.id))


def _list_pending(
    db: Session,
    staff: User,
    expected_role: str,
    actionable_stage: str,
) -> list[InvestmentEnrollmentOut]:
    branch = _branch_for_staff(db, staff, expected_role)
    enrollments = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.branch_office_id == branch.id,
            InvestmentEnrollment.application_status == "pending",
        )
        .order_by(InvestmentEnrollment.created_at, InvestmentEnrollment.id)
        .all()
    )
    results = []
    for enrollment in enrollments:
        reviews = _review_rows(db, enrollment.id)
        if _workflow_stage(enrollment, reviews) == actionable_stage:
            results.append(_enrollment_out(db, enrollment, reviews))
    return results


def list_cashier_pending(
    db: Session,
    cashier: User,
) -> list[InvestmentEnrollmentOut]:
    return _list_pending(db, cashier, "CASHIER", "cashier_pending")


def list_accountant_pending(
    db: Session,
    accountant: User,
) -> list[InvestmentEnrollmentOut]:
    return _list_pending(
        db,
        accountant,
        "BRANCH_ACCOUNTANT",
        "accountant_pending",
    )


def list_manager_pending(
    db: Session,
    manager: User,
) -> list[InvestmentEnrollmentOut]:
    return [
        enrollment
        for enrollment in _list_pending(db, manager, "BRANCH_MANAGER", "manager_pending")
        if enrollment.payment_method == "cash"
    ]


async def _list_approved(
    db: Session,
    staff: User,
    expected_role: str,
) -> list[InvestmentEnrollmentOut]:
    branch = _branch_for_staff(db, staff, expected_role)
    enrollments = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.branch_office_id == branch.id,
            InvestmentEnrollment.application_status == "approved",
        )
        .order_by(InvestmentEnrollment.created_at.desc(), InvestmentEnrollment.id.desc())
        .all()
    )
    results = []
    for enrollment in enrollments:
        reviews = _review_rows(db, enrollment.id)
        if enrollment.payment_method == "online":
            results.append(await _online_enrollment_out(db, enrollment, reviews))
        else:
            results.append(_enrollment_out(db, enrollment, reviews))
    return results


async def list_accountant_approved(
    db: Session,
    accountant: User,
) -> list[InvestmentEnrollmentOut]:
    return await _list_approved(db, accountant, "BRANCH_ACCOUNTANT")


async def list_manager_approved(
    db: Session,
    manager: User,
) -> list[InvestmentEnrollmentOut]:
    return await _list_approved(db, manager, "BRANCH_MANAGER")


async def list_collection_agent_approved(
    db: Session,
    agent: User,
) -> list[InvestmentEnrollmentOut]:
    return await _list_approved(db, agent, "COLLECTION_AGENT")


def list_my_enrollments(
    db: Session,
    staff: User,
    application_status: str,
    limit: int = 100,
    offset: int = 0,
) -> list[InvestmentEnrollmentOut]:
    _branch_for_staff(db, staff)
    enrollments = (
        db.query(InvestmentEnrollment)
        .filter(
            InvestmentEnrollment.submitted_by == staff.id,
            InvestmentEnrollment.application_status == application_status,
        )
        .order_by(
            InvestmentEnrollment.created_at.desc(),
            InvestmentEnrollment.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    return [
        _enrollment_out(db, enrollment, _review_rows(db, enrollment.id))
        for enrollment in enrollments
    ]


async def list_member_enrollments(
    db: Session,
    member: MemberApplication,
) -> list[InvestmentEnrollmentOut]:
    enrollments = (
        db.query(InvestmentEnrollment)
        .filter(InvestmentEnrollment.member_application_id == member.id)
        .order_by(
            InvestmentEnrollment.created_at.desc(),
            InvestmentEnrollment.id.desc(),
        )
        .all()
    )
    results = []
    for enrollment in enrollments:
        reviews = _review_rows(db, enrollment.id)
        if enrollment.payment_method == "online":
            results.append(await _online_enrollment_out(db, enrollment, reviews))
        else:
            results.append(_enrollment_out(db, enrollment, reviews))
    return results
