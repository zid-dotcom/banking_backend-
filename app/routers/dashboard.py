from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import require_roles
from app.schemas.dashboard import CentralDashboardOut
from app.services.dashboard_service import get_central_dashboard

router = APIRouter()


@router.get(
    "/central/dashboard",
    response_model=CentralDashboardOut,
    tags=["Central Dashboard APIs"],
    summary="Get central office overview",
    description="**Allowed roles:** CEO, GM, SUPER_ADMIN. Shows counts from current office, employee, and login records.",
)
def central_dashboard(
    db: Session = Depends(get_db),
    _=Depends(require_roles("CEO", "GM")),
):
    return get_central_dashboard(db)
