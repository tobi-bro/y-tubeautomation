"""Authentication endpoints: register, login, refresh, logout, me."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.api.deps import DBSession, require_auth_rate_limit
from app.core.exceptions import AppError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    get_current_user,
    hash_password,
    is_revoked,
    revoke_token,
    verify_password,
)
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import Message, Token, TokenRefresh, UserCreate, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(
    payload: UserCreate,
    request: Request,
    db: DBSession,
):
    require_auth_rate_limit(request)
    if db.query(User).filter(User.email == payload.email).first():
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            message="Email already registered",
            code="email_exists",
        )
    user = User(
        email=payload.email,
        name=payload.name,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login", response_model=Token)
def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    require_auth_rate_limit(request)
    user = db.query(User).filter(User.email == form_data.username).first()
    if (
        not user
        or not user.hashed_password
        or not verify_password(form_data.password, user.hashed_password)
    ):
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            message="Incorrect email or password",
            code="invalid_credentials",
        )
    if not user.is_active:
        raise AppError(
            status_code=status.HTTP_400_BAD_REQUEST,
            message="Account is inactive",
            code="account_inactive",
        )
    access_token = create_access_token(user.id)
    refresh_token = create_refresh_token(user.id)
    return {
        "access_token": access_token,
        "refresh_token": refresh_token,
        "token_type": "bearer",
    }


@router.post("/refresh", response_model=Token)
def refresh(
    payload: TokenRefresh,
    request: Request,
    db: DBSession,
):
    require_auth_rate_limit(request)
    decoded = decode_token(payload.refresh_token)
    if (
        not decoded
        or decoded.get("type") != "refresh"
        or is_revoked(payload.refresh_token)
    ):
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            message="Invalid or revoked refresh token",
            code="invalid_token",
        )
    try:
        user_id = int(decoded.get("sub"))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            message="Invalid token",
            code="invalid_token",
        )
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active:
        raise AppError(
            status_code=status.HTTP_401_UNAUTHORIZED,
            message="User not found",
            code="invalid_token",
        )
    # Rotate refresh token and revoke the old one.
    new_access = create_access_token(user.id)
    new_refresh = create_refresh_token(user.id)
    revoke_token(payload.refresh_token)
    return {
        "access_token": new_access,
        "refresh_token": new_refresh,
        "token_type": "bearer",
    }


@router.post("/logout", response_model=Message)
def logout(
    payload: TokenRefresh,
    request: Request,
):
    require_auth_rate_limit(request)
    revoke_token(payload.refresh_token)
    return {"message": "Logged out"}


@router.get("/me", response_model=UserOut)
def me(current_user: User = Depends(get_current_user)):
    return current_user
