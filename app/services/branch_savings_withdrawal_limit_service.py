from datetime import datetime

from sqlalchemy.orm import Session

from app.models.branch_savings_withdrawal_limit import BranchSavingsWithdrawalLimit
from app.models.office import Office
from app.models.user import User
from app.schemas.branch_savings_withdrawal_limit import (
    BranchSavingsWithdrawalLimitOut,
    BranchSavingsWithdrawalLimitSet,
)
from app.services.branch_cash_day_common import _branch_for_user, _commit


def _limit_out(
    branch: Office,
    setting: BranchSavingsWithdrawalLimit | None,
) -> BranchSavingsWithdrawalLimitOut:
    return BranchSavingsWithdrawalLimitOut(
        branch_code=branch.code,
        daily_limit=setting.daily_limit if setting else None,
        updated_by_user_id=setting.updated_by_user_id if setting else None,
        updated_at=setting.updated_at if setting else None,
    )


def get_manager_daily_withdrawal_limit(
    db: Session,
    manager: User,
) -> BranchSavingsWithdrawalLimitOut:
    branch = _branch_for_user(db, manager, "BRANCH_MANAGER")
    setting = (
        db.query(BranchSavingsWithdrawalLimit)
        .filter(BranchSavingsWithdrawalLimit.branch_office_id == branch.id)
        .first()
    )
    return _limit_out(branch, setting)


def set_manager_daily_withdrawal_limit(
    db: Session,
    manager: User,
    data: BranchSavingsWithdrawalLimitSet,
) -> BranchSavingsWithdrawalLimitOut:
    branch = _branch_for_user(db, manager, "BRANCH_MANAGER")
    setting = (
        db.query(BranchSavingsWithdrawalLimit)
        .filter(BranchSavingsWithdrawalLimit.branch_office_id == branch.id)
        .with_for_update()
        .first()
    )
    if setting is None:
        setting = BranchSavingsWithdrawalLimit(
            branch_office_id=branch.id,
            daily_limit=data.daily_limit,
            updated_by_user_id=manager.id,
            updated_at=datetime.utcnow(),
        )
        db.add(setting)
    else:
        setting.daily_limit = data.daily_limit
        setting.updated_by_user_id = manager.id
        setting.updated_at = datetime.utcnow()

    _commit(db, "Could not save the branch's daily Savings withdrawal limit")
    return _limit_out(branch, setting)
