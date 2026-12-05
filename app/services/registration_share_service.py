import secrets
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.member_application import MemberApplication
from app.models.share import Share
from app.models.share_setting import ShareSetting
from app.schemas.member_registration import InitialRegistrationSharesOut

INITIAL_REGISTRATION_SHARE_COUNT = 2


def get_active_share_setting(db: Session) -> ShareSetting:
    setting = (
        db.query(ShareSetting)
        .filter(ShareSetting.is_active.is_(True))
        .order_by(ShareSetting.id.desc())
        .first()
    )
    if setting is None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "An active share price must be configured before member registration",
        )
    return setting


def get_initial_registration_share(
    db: Session,
    application: MemberApplication,
    *,
    for_update: bool = False,
) -> Share | None:
    query = db.query(Share).filter(
        Share.member_application_id == application.id,
        Share.source_type == "registration",
    )
    if for_update:
        query = query.with_for_update()
    return query.first()


def create_initial_registration_share(
    db: Session,
    application: MemberApplication,
    submitted_by: int,
    share_amount: Decimal,
) -> Share:
    share_total = share_amount * INITIAL_REGISTRATION_SHARE_COUNT
    share = Share(
        member_application_id=application.id,
        member_code=None,
        share_number=f"REG-{secrets.token_hex(8).upper()}",
        number_of_shares=INITIAL_REGISTRATION_SHARE_COUNT,
        share_amount=share_amount,
        total_amount=share_total,
        payment_method=application.payment_method.upper(),
        transaction_id=application.payment_transaction_id,
        payment_proof=application.payment_proof_key,
        status="PENDING",
        source_type="registration",
        submitted_by=submitted_by,
    )
    db.add(share)
    return share


def registration_share_details(
    db: Session,
    application: MemberApplication,
) -> tuple[InitialRegistrationSharesOut | None, Decimal]:
    share = get_initial_registration_share(db, application)
    if share is None:
        return None, application.membership_fee
    return (
        InitialRegistrationSharesOut(
            share_number=share.share_number,
            number_of_shares=share.number_of_shares,
            share_amount=share.share_amount,
            total_amount=share.total_amount,
            status=share.status,
        ),
        application.membership_fee + share.total_amount,
    )
