from datetime import timezone

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session
from app.core.access import user_can_access
from app.core.database import get_db
from app.core.security import decode_token
from app.models.member_application import MemberApplication
from app.models.member_login import MemberLogin
from app.models.user import User
from app.models.role import Role

bearer_scheme = HTTPBearer(
    auto_error=False,
    description="Paste the access_token returned by a login endpoint.",
)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_token(credentials.credentials)
        if payload.get("principal_type", "staff") != "staff":
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid account type")
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.get(User, user_id)
    if not user or not user_can_access(db, user):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not allowed")
    return user


def get_current_member(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> MemberApplication:
    if credentials is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_token(credentials.credentials)
        if payload.get("principal_type") != "member":
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid account type")
        login_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")

    login = db.get(MemberLogin, login_id)
    if (
        not login
        or login.password_hash is None
        or login.activated_at is None
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Member account not allowed")
    if (
        login.activation_issued_at is not None
        and login.activated_at is not None
        and login.activation_issued_at > login.activated_at
    ):
        token_issued_at = payload.get("iat")
        reset_time = login.updated_at.replace(tzinfo=timezone.utc).timestamp()
        if (
            not isinstance(token_issued_at, (int, float))
            or token_issued_at < reset_time
        ):
            raise HTTPException(
                status.HTTP_401_UNAUTHORIZED,
                "Member session is no longer valid",
            )
    application = db.get(MemberApplication, login.member_application_id)
    if (
        not application
        or application.application_status != "approved"
        or not application.member_code
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Member account not allowed")
    return application


def require_roles(*allowed_codes: str):
    def checker(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> User:
        role = db.get(Role, user.role_id)
        if role.code != "SUPER_ADMIN" and role.code not in allowed_codes:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission for this action")
        return user
    return checker