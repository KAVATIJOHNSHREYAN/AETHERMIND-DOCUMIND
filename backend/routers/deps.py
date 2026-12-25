from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.core.security import (
    SESSION_COOKIE_NAME,
    decode_access_token,
    hash_password,
)
from backend.db.models import AuditLog, User, UserSettings
from backend.db.session import get_db

DEFAULT_LOCAL_EMAIL = "workspace@documind.local"


def get_or_create_default_user(db: Session) -> User:
    user = db.scalar(select(User).where(User.email == DEFAULT_LOCAL_EMAIL))
    if not user:
        user = User(
            email=DEFAULT_LOCAL_EMAIL,
            full_name="Local Workspace",
            password_hash=hash_password("documind-local-default"),
            role="admin",
            is_verified=True,
        )
        db.add(user)
        db.flush()
        db.add(UserSettings(user_id=user.id))
        db.commit()
        db.refresh(user)
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """Resolve authenticated user from JWT cookie, falling back to local workspace user."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        payload = decode_access_token(token)
        if payload and payload.get("sub"):
            user = db.get(User, int(payload["sub"]))
            if user:
                return user
    return get_or_create_default_user(db)


def record_audit(db: Session, user_id: int | None, action: str, detail: str = "", request: Request | None = None) -> None:
    ip = request.client.host if (request and request.client) else ""
    db.add(AuditLog(user_id=user_id, action=action, detail=detail[:500], ip_address=ip))
    db.commit()
