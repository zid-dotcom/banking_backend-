from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.security import create_access_token
from app.models.office import Office
from app.models.role import Role
from app.models.user import User
from app.schemas.auth import TokenResponse, MeResponse
from app.services.auth_service import authenticate_user

router = APIRouter(prefix="/auth")


@router.post(
    "/login",
    response_model=TokenResponse,
    tags=["Public APIs"],
    summary="Login and get JWT token",
    description="**Allowed roles:** no login needed",
)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = authenticate_user(db, form.username, form.password)
    if not user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Wrong username or password")
    return TokenResponse(access_token=create_access_token(user.id))


@router.get(
    "/me",
    response_model=MeResponse,
    tags=["All Logged-in Users"],
    summary="Who am I (role and office)",
    description="**Allowed roles:** every logged-in user",
)
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    role = db.get(Role, user.role_id)
    office = db.get(Office, user.office_id)
    return MeResponse(
        username=user.username,
        full_name=user.full_name,
        role_code=role.code,
        role_name=role.name,
        office_code=office.code,
        office_name=office.name,
        referral_code=user.referral_code,
    )