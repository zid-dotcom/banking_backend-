from fastapi import APIRouter, Depends, Response, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models.user import User
from app.schemas.cost_centre import (
    CostCentreBranchAssignment,
    CostCentreCreate,
    CostCentreOut,
)
from app.services import cost_centre_service

router = APIRouter()


@router.post(
    "/finance/cost-centres",
    response_model=CostCentreOut,
    status_code=status.HTTP_201_CREATED,
    tags=["Finance Cost Centre APIs"],
    summary="Create an unassigned cost centre",
    description="**Allowed roles:** FINANCE_HEAD, SUPER_ADMIN. The system generates its code. Assign it to one branch after the branch has been created.",
)
def finance_create_cost_centre(
    data: CostCentreCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("FINANCE_HEAD")),
):
    return cost_centre_service.create_cost_centre(db, data, created_by=user)


@router.get(
    "/finance/cost-centres",
    response_model=list[CostCentreOut],
    tags=["Finance Cost Centre APIs"],
    summary="List cost centres",
    description="**Allowed roles:** FINANCE_HEAD, SUPER_ADMIN. Includes unassigned centres and their branch assignment/lock status.",
)
def finance_list_cost_centres(
    db: Session = Depends(get_db),
    _=Depends(require_roles("FINANCE_HEAD")),
):
    return cost_centre_service.list_cost_centres(db)


@router.get(
    "/finance/cost-centres/{cost_centre_code}",
    response_model=CostCentreOut,
    tags=["Finance Cost Centre APIs"],
    summary="Get cost-centre details",
    description="**Allowed roles:** FINANCE_HEAD, SUPER_ADMIN. Includes the linked branch and its hierarchy details.",
)
def finance_get_cost_centre(
    cost_centre_code: str,
    db: Session = Depends(get_db),
    _=Depends(require_roles("FINANCE_HEAD")),
):
    return cost_centre_service.get_cost_centre(db, cost_centre_code)


@router.delete(
    "/finance/cost-centres/{cost_centre_code}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    tags=["Finance Cost Centre APIs"],
    summary="Delete an unused cost centre",
    description="**Allowed roles:** FINANCE_HEAD, SUPER_ADMIN. Deletion is blocked after financial activity or when other records reference the cost centre.",
)
def finance_delete_cost_centre(
    cost_centre_code: str,
    db: Session = Depends(get_db),
    _=Depends(require_roles("FINANCE_HEAD")),
):
    cost_centre_service.delete_cost_centre(db, cost_centre_code)


@router.post(
    "/finance/cost-centres/{cost_centre_code}/assign",
    response_model=CostCentreOut,
    tags=["Finance Cost Centre APIs"],
    summary="Assign a cost centre to an existing branch",
    description="**Allowed roles:** FINANCE_HEAD, SUPER_ADMIN. Fails if the cost centre is already assigned or the branch already has another cost centre.",
)
def finance_assign_cost_centre(
    cost_centre_code: str,
    data: CostCentreBranchAssignment,
    db: Session = Depends(get_db),
    _=Depends(require_roles("FINANCE_HEAD")),
):
    return cost_centre_service.assign_cost_centre(
        db,
        cost_centre_code,
        data.branch_office_code,
    )


@router.patch(
    "/finance/cost-centres/{cost_centre_code}/branch",
    response_model=CostCentreOut,
    tags=["Finance Cost Centre APIs"],
    summary="Correct an unused cost-centre branch assignment",
    description="**Allowed roles:** FINANCE_HEAD, SUPER_ADMIN. An assignment can be corrected only before financial activity locks it.",
)
def finance_correct_cost_centre_branch(
    cost_centre_code: str,
    data: CostCentreBranchAssignment,
    db: Session = Depends(get_db),
    _=Depends(require_roles("FINANCE_HEAD")),
):
    return cost_centre_service.correct_cost_centre_branch(
        db,
        cost_centre_code,
        data.branch_office_code,
    )
