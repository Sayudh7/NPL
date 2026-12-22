"""Authentication business logic."""

from datetime import UTC, datetime

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.exceptions import APIError
from app.core.security import create_access_token, verify_password
from app.models.auth import User
from app.schemas.auth import TokenResponse, UserProfile


def serialize_user(user: User) -> UserProfile:
    """Convert ORM User + Role into a safe UserProfile DTO."""
    return UserProfile(
        user_id=user.user_id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role.name,
        is_active=user.is_active,
        last_login_at=user.last_login_at,
    )


def authenticate_user(db: Session, username: str, password: str) -> TokenResponse:
    """Verify credentials, record last login timestamp, and issue a signed JWT."""
    stmt = select(User).options(joinedload(User.role)).where(User.username == username)
    user = db.execute(stmt).scalar_one_or_none()

    if user is None or not verify_password(password, user.password_hash):
        raise APIError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_CREDENTIALS",
            message="Invalid username or password.",
        )

    if not user.is_active:
        raise APIError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="ACCOUNT_DISABLED",
            message="This account has been deactivated by an administrator.",
        )

    user.last_login_at = datetime.now(UTC)
    db.commit()
    db.refresh(user)

    settings = get_settings()
    token = create_access_token(subject=str(user.user_id), role=user.role.name)
    return TokenResponse(
        access_token=token,
        expires_in_minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES,
        user=serialize_user(user),
    )
