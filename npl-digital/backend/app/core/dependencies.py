"""FastAPI authentication and RBAC dependencies."""

import jwt
from fastapi import Depends, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.exceptions import APIError
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models.auth import User
from app.models.match import MatchScorer

bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    """Validate Bearer JWT and return the active database User with Role loaded."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise APIError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="AUTHENTICATION_REQUIRED",
            message="Valid Bearer authentication token is required.",
        )

    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError) as exc:
        raise APIError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="INVALID_TOKEN",
            message="Authentication token is invalid or expired.",
        ) from exc

    stmt = select(User).options(joinedload(User.role)).where(User.user_id == user_id)
    user = db.execute(stmt).scalar_one_or_none()
    if user is None or not user.is_active:
        raise APIError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            code="USER_INACTIVE_OR_MISSING",
            message="User account does not exist or has been deactivated.",
        )
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    """Ensure the authenticated user holds the `admin` role."""
    if current_user.role.name != "admin":
        raise APIError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="ADMIN_ROLE_REQUIRED",
            message="Administrator privileges are required for this action.",
        )
    return current_user


def require_scorer_for_match(
    match_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    """Allow `admin` or a `scorer` explicitly assigned to `match_id`."""
    if current_user.role.name == "admin":
        return current_user

    if current_user.role.name != "scorer":
        raise APIError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="SCORER_ROLE_REQUIRED",
            message="Scorer or Administrator privileges are required.",
        )

    assignment = db.execute(
        select(MatchScorer).where(
            MatchScorer.match_id == match_id,
            MatchScorer.user_id == current_user.user_id,
        )
    ).scalar_one_or_none()
    if assignment is None:
        raise APIError(
            status_code=status.HTTP_403_FORBIDDEN,
            code="MATCH_NOT_ASSIGNED",
            message="You are not assigned to score this match.",
        )
    return current_user
