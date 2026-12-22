"""Authentication endpoints: login and current user profile."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_admin
from app.database.session import get_db
from app.models.auth import User
from app.schemas.auth import LoginRequest, TokenResponse, UserProfile
from app.services.auth_service import authenticate_user, serialize_user

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """Authenticate an admin or scorer user and return a JWT access token."""
    return authenticate_user(db, username=payload.username, password=payload.password)


@router.get("/me", response_model=UserProfile)
def read_current_user(current_user: User = Depends(get_current_user)) -> UserProfile:
    """Return the currently authenticated user's profile and role."""
    return serialize_user(current_user)


@router.get("/admin-check", response_model=UserProfile)
def admin_access_check(admin_user: User = Depends(require_admin)) -> UserProfile:
    """Verify administrator-only RBAC guard (foundation verification route)."""
    return serialize_user(admin_user)
