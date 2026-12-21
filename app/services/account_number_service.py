from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models.account_product_code import AccountProductCode
from app.models.office import Office
from app.models.savings_account import AccountNumberCounter


def _luhn_check_digit(number: str) -> str:
    total = 0
    double_digit = True
    for character in reversed(number):
        value = int(character)
        if double_digit:
            value *= 2
            if value > 9:
                value -= 9
        total += value
        double_digit = not double_digit
    return str((-total) % 10)


def generate_account_number(
    db: Session,
    branch_id: int,
    product_type: str,
) -> str:
    branch = (
        db.query(Office)
        .filter(Office.id == branch_id)
        .with_for_update()
        .first()
    )
    district = db.get(Office, branch.district_id) if branch and branch.district_id else None
    if (
        not branch
        or branch.office_type != "branch"
        or not branch.account_number_code
        or not district
        or district.office_type != "district"
        or not district.account_number_code
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Branch and district account-number codes must be configured",
        )
    if (
        len(branch.account_number_code) != 3
        or not branch.account_number_code.isdigit()
        or len(district.account_number_code) != 3
        or not district.account_number_code.isdigit()
    ):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Branch or district account-number code is invalid",
        )

    product_code = (
        db.query(AccountProductCode)
        .filter(AccountProductCode.product_type == product_type)
        .first()
    )
    if (
        not product_code
        or len(product_code.bank_code) != 2
        or not product_code.bank_code.isdigit()
    ):
        label = product_type.replace("_", " ").title()
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"{label} product bank code is not configured correctly",
        )

    counter = (
        db.query(AccountNumberCounter)
        .filter(
            AccountNumberCounter.product_type == product_type,
            AccountNumberCounter.branch_office_id == branch.id,
        )
        .with_for_update()
        .first()
    )
    if counter is None:
        serial = 1
        db.add(
            AccountNumberCounter(
                product_type=product_type,
                branch_office_id=branch.id,
                next_serial=2,
            )
        )
    else:
        serial = counter.next_serial
        if serial > 9_999_999:
            label = product_type.replace("_", " ").title()
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"{label} account-number serial range is exhausted for this branch",
            )
        counter.next_serial += 1

    body = (
        product_code.bank_code
        + district.account_number_code
        + branch.account_number_code
        + f"{serial:07d}"
    )
    return body + _luhn_check_digit(body)
