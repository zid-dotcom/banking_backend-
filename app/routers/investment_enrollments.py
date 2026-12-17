from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile as StarletteUploadFile

from app.core.database import get_db
from app.core.dependencies import get_current_user, require_roles
from app.models.user import User
from app.schemas.investment_enrollment import (
    InvestmentEnrollmentAccountantDecision,
    InvestmentEnrollmentCashierDecision,
    InvestmentEnrollmentCreate,
    InvestmentEnrollmentManagerDecision,
    InvestmentEnrollmentOnlinePaymentDecision,
    InvestmentEnrollmentOut,
)
from app.services import investment_enrollment_service

router = APIRouter()


async def _parse_enrollment_submission(
    request: Request,
) -> tuple[InvestmentEnrollmentCreate, StarletteUploadFile | None]:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
    if content_type == "application/json":
        try:
            payload = await request.json()
        except ValueError as exc:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "Request body must contain valid JSON",
            ) from exc
        payment_proof = None
    elif content_type == "multipart/form-data":
        form = await request.form()
        payload = {
            "member_code": form.get("member_code"),
            "scheme_code": form.get("scheme_code"),
            "payment_frequency": form.get("payment_frequency"),
            "payment_method": form.get("payment_method", "cash"),
            "payment_transaction_id": form.get("payment_transaction_id"),
        }
        proof_value = form.get("payment_proof")
        if proof_value is not None and not isinstance(proof_value, StarletteUploadFile):
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "payment_proof must be an uploaded image",
            )
        payment_proof = proof_value
    else:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Use application/json for cash or multipart/form-data for online enrollment",
        )

    try:
        data = InvestmentEnrollmentCreate.model_validate(payload)
    except ValidationError as exc:
        raise RequestValidationError(exc.errors()) from exc
    return data, payment_proof


@router.post(
    "/staff/investment-enrollments",
    response_model=InvestmentEnrollmentOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Staff Investment Enrollment APIs"],
    summary="Submit a cash or online investment enrollment",
    description=(
        "Cash submissions continue to accept JSON. For online submissions, use "
        "multipart/form-data with payment_method=online, payment_transaction_id "
        "(UTR), and payment_proof. The QR and bank details are available from "
        "GET /public/member-registration/settings."
    ),
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                "application/json": {
                    "schema": {
                        "type": "object",
                        "required": [
                            "member_code",
                            "scheme_code",
                            "payment_frequency",
                        ],
                        "properties": {
                            "member_code": {"type": "string", "maxLength": 40},
                            "scheme_code": {"type": "string", "maxLength": 20},
                            "payment_frequency": {
                                "type": "string",
                                "enum": ["daily", "weekly", "monthly"],
                            },
                            "payment_method": {
                                "type": "string",
                                "enum": ["cash", "online"],
                                "default": "cash",
                            },
                            "payment_transaction_id": {
                                "type": "string",
                                "minLength": 3,
                                "maxLength": 120,
                            },
                        },
                    }
                },
                "multipart/form-data": {
                    "schema": {
                        "type": "object",
                        "required": [
                            "member_code",
                            "scheme_code",
                            "payment_frequency",
                            "payment_method",
                        ],
                        "properties": {
                            "member_code": {"type": "string", "maxLength": 40},
                            "scheme_code": {"type": "string", "maxLength": 20},
                            "payment_frequency": {
                                "type": "string",
                                "enum": ["daily", "weekly", "monthly"],
                            },
                            "payment_method": {
                                "type": "string",
                                "enum": ["cash", "online"],
                            },
                            "payment_transaction_id": {
                                "type": "string",
                                "minLength": 3,
                                "maxLength": 120,
                            },
                            "payment_proof": {
                                "type": "string",
                                "format": "binary",
                            },
                        },
                    }
                },
            },
        }
    },
)
async def create_investment_enrollment(
    request: Request,
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    data, payment_proof = await _parse_enrollment_submission(request)
    if data.payment_method == "online":
        return await investment_enrollment_service.create_online_investment_enrollment(
            db,
            data,
            staff,
            payment_proof,
        )
    if payment_proof is not None:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "payment_proof is only accepted for online investment enrollment",
        )
    return investment_enrollment_service.create_investment_enrollment(db, data, staff)


@router.get(
    "/staff/investment-enrollments/my-applications/pending",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Staff Investment Enrollment APIs"],
    summary="List your pending investment enrollments",
)
def list_my_pending_investment_enrollments(
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return investment_enrollment_service.list_my_enrollments(
        db,
        staff,
        "pending",
        limit,
        offset,
    )


@router.get(
    "/staff/investment-enrollments/my-applications/approved",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Staff Investment Enrollment APIs"],
    summary="List your approved investment enrollments",
)
def list_my_approved_investment_enrollments(
    limit: int = Query(default=100, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    staff: User = Depends(get_current_user),
):
    return investment_enrollment_service.list_my_enrollments(
        db,
        staff,
        "approved",
        limit,
        offset,
    )


@router.get(
    "/collection-agent/investment-enrollments/approved",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Collection Agent Daily Cash APIs"],
    summary="List approved cash and online investment enrollments in the agent's branch",
)
async def list_collection_agent_approved_investment_enrollments(
    db: Session = Depends(get_db),
    agent: User = Depends(require_roles("COLLECTION_AGENT")),
):
    return await investment_enrollment_service.list_collection_agent_approved(db, agent)


@router.get(
    "/cashier/investment-enrollments/pending",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Cashier Investment Enrollment APIs"],
)
def list_cashier_pending_investment_enrollments(
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return investment_enrollment_service.list_cashier_pending(db, cashier)


@router.patch(
    "/cashier/investment-enrollments/{application_code}/cash-receipt",
    response_model=InvestmentEnrollmentOut,
    tags=["Cashier Investment Enrollment APIs"],
)
def review_investment_cash_receipt(
    application_code: Annotated[str, Path(min_length=1, max_length=50)],
    data: InvestmentEnrollmentCashierDecision,
    db: Session = Depends(get_db),
    cashier: User = Depends(require_roles("CASHIER")),
):
    return investment_enrollment_service.review_cash_receipt(
        db,
        application_code,
        data,
        cashier,
    )


@router.get(
    "/accountant/investment-enrollments/pending-cash",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Branch Accountant Investment Enrollment APIs"],
)
def list_accountant_pending_investment_enrollments(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return investment_enrollment_service.list_accountant_pending(db, accountant)


@router.get(
    "/accountant/investment-enrollments/approved",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Branch Accountant Investment Enrollment APIs"],
    summary="List approved cash and online investment enrollments",
)
async def list_accountant_approved_investment_enrollments(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await investment_enrollment_service.list_accountant_approved(
        db,
        accountant,
    )


@router.patch(
    "/accountant/investment-enrollments/{application_code}/cash-approval",
    response_model=InvestmentEnrollmentOut,
    tags=["Branch Accountant Investment Enrollment APIs"],
)
def review_investment_cash_as_accountant(
    application_code: Annotated[str, Path(min_length=1, max_length=50)],
    data: InvestmentEnrollmentAccountantDecision,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return investment_enrollment_service.review_cash_as_accountant(
        db,
        application_code,
        data,
        accountant,
    )


@router.get(
    "/branch-manager/investment-enrollments/pending-approval",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Branch Manager Investment Enrollment APIs"],
)
def list_manager_pending_investment_enrollments(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return investment_enrollment_service.list_manager_pending(db, manager)


@router.get(
    "/branch-manager/investment-enrollments/approved",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Branch Manager Investment Enrollment APIs"],
    summary="List approved cash and online investment enrollments",
)
async def list_manager_approved_investment_enrollments(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await investment_enrollment_service.list_manager_approved(db, manager)


@router.patch(
    "/branch-manager/investment-enrollments/{application_code}/decision",
    response_model=InvestmentEnrollmentOut,
    tags=["Branch Manager Investment Enrollment APIs"],
)
def decide_investment_enrollment(
    application_code: Annotated[str, Path(min_length=1, max_length=50)],
    data: InvestmentEnrollmentManagerDecision,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return investment_enrollment_service.decide_as_manager(
        db,
        application_code,
        data,
        manager,
    )


@router.get(
    "/accountant/investment-enrollments/pending-online",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Branch Accountant Online Investment APIs"],
    summary="List online investment enrollments awaiting Branch Accountant action",
)
async def list_accountant_pending_online_investment_enrollments(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await investment_enrollment_service.list_accountant_pending_online(
        db,
        accountant,
    )


@router.patch(
    "/accountant/investment-enrollments/{application_code}/online-payment",
    response_model=InvestmentEnrollmentOut,
    tags=["Branch Accountant Online Investment APIs"],
    summary="Mark an online investment enrollment payment credited or not credited",
)
async def review_online_investment_as_accountant(
    application_code: Annotated[str, Path(min_length=1, max_length=50)],
    data: InvestmentEnrollmentOnlinePaymentDecision,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await investment_enrollment_service.review_online_as_accountant(
        db,
        application_code,
        data,
        accountant,
    )


@router.patch(
    "/accountant/investment-enrollments/{application_code}/forward-to-district",
    response_model=InvestmentEnrollmentOut,
    tags=["Branch Accountant Online Investment APIs"],
    summary="Forward an online investment enrollment payment to District Accountant",
)
async def forward_online_investment_to_district(
    application_code: Annotated[str, Path(min_length=1, max_length=50)],
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await investment_enrollment_service.forward_online_to_district(
        db,
        application_code,
        accountant,
    )


@router.get(
    "/district-accountant/investment-enrollments/pending-online",
    response_model=list[InvestmentEnrollmentOut],
    tags=["District Accountant Online Investment APIs"],
    summary="List online investment payments awaiting District Accountant verification",
)
async def list_district_pending_online_investment_enrollments(
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await investment_enrollment_service.list_district_pending_online(
        db,
        accountant,
    )


@router.patch(
    "/district-accountant/investment-enrollments/{application_code}/online-payment",
    response_model=InvestmentEnrollmentOut,
    tags=["District Accountant Online Investment APIs"],
    summary="Verify an online investment payment as District Accountant",
)
async def review_online_investment_as_district_accountant(
    application_code: Annotated[str, Path(min_length=1, max_length=50)],
    data: InvestmentEnrollmentOnlinePaymentDecision,
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("DISTRICT_ACCOUNTANT")),
):
    return await investment_enrollment_service.review_online_as_district_accountant(
        db,
        application_code,
        data,
        accountant,
    )


@router.patch(
    "/accountant/investment-enrollments/{application_code}/forward-to-manager",
    response_model=InvestmentEnrollmentOut,
    tags=["Branch Accountant Online Investment APIs"],
    summary="Forward a credited online investment enrollment to Branch Manager",
)
async def forward_online_investment_to_manager(
    application_code: Annotated[str, Path(min_length=1, max_length=50)],
    db: Session = Depends(get_db),
    accountant: User = Depends(require_roles("BRANCH_ACCOUNTANT")),
):
    return await investment_enrollment_service.forward_online_to_manager(
        db,
        application_code,
        accountant,
    )


@router.get(
    "/branch-manager/investment-enrollments/pending-online-approval",
    response_model=list[InvestmentEnrollmentOut],
    tags=["Branch Manager Online Investment APIs"],
    summary="List online investment enrollments awaiting Branch Manager approval",
)
async def list_manager_pending_online_investment_enrollments(
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await investment_enrollment_service.list_manager_pending_online(
        db,
        manager,
    )


@router.patch(
    "/branch-manager/investment-enrollments/{application_code}/online-decision",
    response_model=InvestmentEnrollmentOut,
    tags=["Branch Manager Online Investment APIs"],
    summary="Approve or reject an online investment enrollment",
)
async def decide_online_investment_enrollment(
    application_code: Annotated[str, Path(min_length=1, max_length=50)],
    data: InvestmentEnrollmentManagerDecision,
    db: Session = Depends(get_db),
    manager: User = Depends(require_roles("BRANCH_MANAGER")),
):
    return await investment_enrollment_service.decide_online_as_manager(
        db,
        application_code,
        data,
        manager,
    )
