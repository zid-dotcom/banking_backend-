from sqlalchemy.orm import Session
from app.core.access import user_can_access
from app.core.security import verify_password
from app.models.user import User


def authenticate_user(db: Session, username: str, password: str) -> User | None:
    user = db.query(User).filter(User.username == username).first()
    if not user or not user_can_access(db, user):
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user