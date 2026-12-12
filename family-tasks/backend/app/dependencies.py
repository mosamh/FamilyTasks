from uuid import UUID

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.models import User

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(401, "Authentication required")
    try:
        payload = jwt.decode(credentials.credentials, settings.secret_key, algorithms=["HS256"])
        if payload.get("type") != "access":
            raise ValueError("Wrong token type")
        user_id = UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(401, "Invalid or expired access token") from None
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(401, "User is inactive or unavailable")
    return user


def require_family(user: User = Depends(get_current_user)) -> User:
    if user.family_id is None:
        raise HTTPException(409, "Join or create a family first")
    return user


def require_admin(user: User = Depends(require_family)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Administrator role required")
    return user
