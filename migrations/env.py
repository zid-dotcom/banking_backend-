from logging.config import fileConfig

from sqlalchemy import create_engine
from sqlalchemy import pool

from alembic import context
from app.core.config import DATABASE_URL
from app.core.database import Base
from app.models.account_product_code import (  # noqa: F401
    AccountProductCode,
    AccountProductType,
)
from app.models.branch_cash_day import (  # noqa: F401
    BranchCashDay,
    BranchCashDayAudit,
    BranchCashTransaction,
)
from app.models.branch_bank_balance import (  # noqa: F401
    BranchBankAccount,
    BranchBankCredit,
    BranchBankOutflow,
    BranchBankTransaction,
    BranchCashDayAdditionalOpening,
)
from app.models.branch_savings_withdrawal_limit import (  # noqa: F401
    BranchSavingsWithdrawalLimit,
)
from app.models.cost_centre import CostCentre  # noqa: F401
from app.models.account_application import (  # noqa: F401
    FixedDepositAccountApplication,
    SavingsAccountApplication,
)
from app.models.employee import Employee  # noqa: F401
from app.models.deposit_scheme import DepositScheme  # noqa: F401
from app.models.fixed_deposit_account import FixedDepositAccount  # noqa: F401
from app.models.fixed_deposit_savings_transfer import (  # noqa: F401
    FixedDepositSavingsTransfer,
)
from app.models.fixed_deposit_application_review import (  # noqa: F401
    FixedDepositApplicationReview,
)
from app.models.investment_scheme import InvestmentScheme  # noqa: F401
from app.models.investment_enrollment import (  # noqa: F401
    InvestmentEnrollment,
    InvestmentEnrollmentPayment,
    InvestmentEnrollmentReview,
)
from app.models.loan_scheme import LoanScheme  # noqa: F401
from app.models.member_application import MemberApplication  # noqa: F401
from app.models.member_login import MemberLogin  # noqa: F401
from app.models.member_registration_settings import MemberRegistrationSettings  # noqa: F401
from app.models.office import Office  # noqa: F401
from app.models.role import Role  # noqa: F401
from app.models.savings_scheme import SavingsScheme  # noqa: F401
from app.models.savings_account import (  # noqa: F401
    AccountNumberCounter,
    SavingsAccount,
    SavingsAccountTransaction,
    SavingsCashApplicationReview,
)
from app.models.share import Share  # noqa: F401
from app.models.share_setting import ShareSetting  # noqa: F401
from app.models.share_workflow import ShareWorkflowReview  # noqa: F401
from app.models.user import User  # noqa: F401
from app.models.agriculture import (
    AgricultureFarmer,
    AgricultureLandDetail,
    AgricultureCrop,
    AgricultureInputCategory,
    AgricultureInput
)


config = context.config


if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    context.configure(
        url=DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    connectable = create_engine(
        DATABASE_URL,
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
