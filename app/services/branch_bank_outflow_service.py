import logging
from datetime import datetime

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.branch_bank_balance import (
    BranchBankOutflow,
    BranchBankTransaction,
)
from app.models.branch_cash_day import BranchCashDay
from app.models.office import Office
from app.models.role import Role
from app.models.user import User
from app.schemas.branch_bank_balance import (
    BranchBankOutflowCreate,
    BranchBankOutflowDecision,
    BranchBankOutflowListOut,
    BranchBankOutflowOut,
)
from app.services.branch_bank_balance_service import record_bank_movement
from app.services.branch_cash_day_common import _branch_for_user, _business_today
from app.services.object_storage_service import (
    create_private_download_url,
    delete_private_objects,
    upload_image,
)

logger = logging.getLogger(__name__)


def _outflow_out(db: Session, outflow: BranchBankOutflow) -> BranchBankOutflowOut:
    bank_transaction = (
        db.get(BranchBankTransaction, outflow.bank_transaction_id)
        if outflow.bank_transaction_id is not None
        else None
    )
    submitter = db.get(User, outflow.submitted_by_user_id)
    reviewer = (
        db.get(User, outflow.reviewed_by_user_id)
        if outflow.reviewed_by_user_id is not None
        else None
    )
    if submitter is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Bank outflow references a missing submitting user",
        )
    if outflow.reviewed_by_user_id is not None and reviewer is None:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Bank outflow references a missing reviewing user",
        )
    return BranchBankOutflowOut(
        id=outflow.id,
        bank_transaction_id=outflow.bank_transaction_id,
        transaction_type=outflow.transaction_type,
        amount=outflow.amount,
        status=outflow.status,
        destination_account_number=outflow.destination_account_number,
        utr_number=outflow.utr_number,
        payee_name=outflow.payee_name,
        description=outflow.description,
        business_date=outflow.business_date,
        submitted_by_user_id=outflow.submitted_by_user_id,
        submitted_by_name=submitter.full_name,
        submitted_at=outflow.submitted_at,
        reviewed_by_user_id=outflow.reviewed_by_user_id,
        reviewed_by_name=reviewer.full_name if reviewer is not None else None,
        reviewed_at=outflow.reviewed_at,
        review_note=outflow.review_note,
        bank_balance_after=(
            bank_transaction.balance_after
            if bank_transaction is not None
            else None
        ),
        payment_proof_endpoint=(
            f"/branch-bank-balance/outflows/{outflow.id}/payment-proof"
            if outflow.payment_proof_key is not None
            else None
        ),
    )


async def submit_branch_bank_outflow(
    db: Session,
    accountant: User,
    data: BranchBankOutflowCreate,
    payment_proof: UploadFile,
) -> BranchBankOutflowOut:
    branch = _branch_for_user(db, accountant, "BRANCH_ACCOUNTANT")
    submitted_at = datetime.utcnow()
    outflow = BranchBankOutflow(
        branch_office_id=branch.id,
        transaction_type=data.transaction_type,
        amount=data.amount,
        status="pending",
        destination_account_number=data.destination_account_number,
        utr_number=data.utr_number,
        payee_name=data.payee_name,
        description=data.description,
        business_date=_business_today(),
        submitted_by_user_id=accountant.id,
        submitted_at=submitted_at,
    )
    payment_proof_key = None
    try:
        payment_proof_key, _ = await upload_image(
            payment_proof,
            key_prefix="branch_bank_outflow_payment_proofs",
            is_public=False,
        )
        outflow.payment_proof_key = payment_proof_key
        db.add(outflow)
        db.commit()
        db.refresh(outflow)
    except HTTPException:
        db.rollback()
        if payment_proof_key is not None:
            await delete_private_objects([payment_proof_key])
        raise
    except IntegrityError as exc:
        db.rollback()
        if payment_proof_key is not None:
            await delete_private_objects([payment_proof_key])
        logger.exception("Branch bank outflow conflicted with an existing record")
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Branch bank outflow could not be submitted; refresh and retry",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        if payment_proof_key is not None:
            await delete_private_objects([payment_proof_key])
        logger.exception("Could not submit branch bank outflow")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not submit branch bank outflow",
        ) from exc
    return _outflow_out(db, outflow)


async def get_branch_bank_outflow_payment_proof_url(
    db: Session,
    staff: User,
    outflow_id: int,
) -> str:
    role = db.get(Role, staff.role_id)
    allowed_roles = {"BRANCH_ACCOUNTANT", "BRANCH_MANAGER", "CASHIER"}
    if role is None or role.code not in allowed_roles:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Role is not allowed to view branch bank outflow proof",
        )
    branch = _branch_for_user(db, staff, role.code)
    outflow = (
        db.query(BranchBankOutflow)
        .filter(
            BranchBankOutflow.id == outflow_id,
            BranchBankOutflow.branch_office_id == branch.id,
        )
        .first()
    )
    if outflow is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bank outflow not found")
    if outflow.payment_proof_key is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Payment proof is not available for this outflow",
        )
    return await create_private_download_url(outflow.payment_proof_key)


def decide_branch_bank_outflow(
    db: Session,
    manager: User,
    outflow_id: int,
    data: BranchBankOutflowDecision,
) -> BranchBankOutflowOut:
    branch = _branch_for_user(db, manager, "BRANCH_MANAGER")
    db.query(Office).filter(Office.id == branch.id).with_for_update().first()
    outflow = (
        db.query(BranchBankOutflow)
        .filter(
            BranchBankOutflow.id == outflow_id,
            BranchBankOutflow.branch_office_id == branch.id,
        )
        .with_for_update()
        .first()
    )
    if outflow is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Bank outflow not found")
    if outflow.status != "pending":
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Bank outflow has already been reviewed",
        )

    try:
        if data.decision == "approved":
            cash_day = (
                db.query(BranchCashDay)
                .filter(
                    BranchCashDay.branch_office_id == branch.id,
                    BranchCashDay.business_date == outflow.business_date,
                )
                .first()
            )
            transaction = record_bank_movement(
                db,
                branch,
                outflow.amount,
                "debit",
                outflow.transaction_type,
                manager,
                outflow.business_date,
                "accountant_bank_outflow",
                outflow.id,
                cash_day.id if cash_day is not None else None,
                outflow.description,
            )
            outflow.bank_transaction_id = transaction.id
            outflow.status = "approved"
        else:
            outflow.status = "rejected"
        outflow.reviewed_by_user_id = manager.id
        outflow.reviewed_at = datetime.utcnow()
        outflow.review_note = data.note
        db.commit()
        db.refresh(outflow)
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        logger.exception("Branch bank outflow decision conflicted")
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Bank outflow could not be reviewed; refresh and retry",
        ) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        logger.exception("Could not save branch bank outflow decision")
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR,
            "Could not save branch bank outflow decision",
        ) from exc
    return _outflow_out(db, outflow)


def list_branch_bank_outflows(
    db: Session,
    staff: User,
    role_code: str,
    limit: int,
    offset: int,
    outflow_status: str | None = None,
) -> BranchBankOutflowListOut:
    branch = _branch_for_user(db, staff, role_code)
    query = db.query(BranchBankOutflow).filter(
        BranchBankOutflow.branch_office_id == branch.id
    )
    if outflow_status is not None:
        query = query.filter(BranchBankOutflow.status == outflow_status)
    total = query.count()
    outflows = (
        query.order_by(
            BranchBankOutflow.business_date.desc(),
            BranchBankOutflow.submitted_at.desc(),
            BranchBankOutflow.id.desc(),
        )
        .offset(offset)
        .limit(limit)
        .all()
    )
    return BranchBankOutflowListOut(
        items=[_outflow_out(db, outflow) for outflow in outflows],
        total=total,
        limit=limit,
        offset=offset,
    )
