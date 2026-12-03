"""Security utilities: password hashing, JWT access/refresh tokens, Fernet
encryption, OAuth state signing, auth dependencies, and token revocation.

JWTs carry a ``jti`` claim so individual tokens can be revoked on logout /
refresh rotation. Revocation is kept in memory for development; production
should back this with Redis.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional
import base64
import threading
import uuid

import bcrypt
from cryptography.fernet import Fernet
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import get_db
from app.models.user import User

ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_TYPE = "refresh"

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/auth/login")

# --------------------------------------------------------------------------- #
# Password hashing (bcrypt)
# --------------------------------------------------------------------------- #


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


# --------------------------------------------------------------------------- #
# JWT access / refresh tokens
# --------------------------------------------------------------------------- #


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_access_token(subject: str | int, expires_delta: Optional[timedelta] = None) -> str:
    return _create_token(
        {"sub": str(subject), "type": ACCESS_TOKEN_TYPE},
        expires_delta or timedelta(minutes=settings.access_token_expire_minutes),
    )


def create_refresh_token(subject: str | int, expires_delta: Optional[timedelta] = None) -> str:
    return _create_token(
        {"sub": str(subject), "type": REFRESH_TOKEN_TYPE},
        expires_delta or timedelta(days=settings.refresh_token_expire_days),
    )


def _create_token(data: Dict[str, Any], expires_delta: timedelta) -> str:
    to_encode = data.copy()
    to_encode.update(
        {
            "jti": str(uuid.uuid4()),
            "exp": _now() + expires_delta,
            "iat": _now(),
        }
    )
    return jwt.encode(to_encode, settings.secret_key, algorithm=ALGORITHM)


def decode_token(token: str) -> Optional[Dict[str, Any]]:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except JWTError:
        return None


# --------------------------------------------------------------------------- #
# Token revocation (in-memory, dev-friendly)
# --------------------------------------------------------------------------- #

_revoked_tokens: Dict[str, float] = {}
_revoked_lock = threading.Lock()


def revoke_token(token: str) -> None:
    """Mark a token's JTI as revoked until its natural expiry."""
    payload = decode_token(token)
    if not payload:
        return
    jti = payload.get("jti")
    exp = payload.get("exp")
    if jti is None or exp is None:
        return
    with _revoked_lock:
        _revoked_tokens[jti] = float(exp)
    _purge_revoked()


def is_revoked(token: str) -> bool:
    payload = decode_token(token)
    if not payload:
        return True
    jti = payload.get("jti")
    if jti is None:
        return False
    with _revoked_lock:
        expiry = _revoked_tokens.get(jti)
    if expiry is None:
        return False
    _purge_revoked()
    return _now().timestamp() < expiry


def _purge_revoked() -> None:
    now = _now().timestamp()
    with _revoked_lock:
        expired = [jti for jti, expiry in _revoked_tokens.items() if now >= expiry]
        for jti in expired:
            _revoked_tokens.pop(jti, None)


# --------------------------------------------------------------------------- #
# Fernet encryption for OAuth tokens at rest
# --------------------------------------------------------------------------- #


def _fernet_key() -> bytes:
    return base64.urlsafe_b64encode(settings.secret_key.encode().ljust(32)[:32])


def encrypt_token(plaintext: str) -> str:
    return Fernet(_fernet_key()).encrypt(plaintext.encode()).decode()


def decrypt_token(ciphertext: str) -> str:
    return Fernet(_fernet_key()).decrypt(ciphertext.encode()).decode()


# --------------------------------------------------------------------------- #
# OAuth state signing
# --------------------------------------------------------------------------- #


def create_oauth_state(user_id: int) -> str:
    """Signed, tamper-proof OAuth state token valid for 30 minutes."""
    expire = _now() + timedelta(minutes=30)
    payload = {"sub": str(user_id), "type": "oauth_state", "exp": expire}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_oauth_state(state: str) -> Optional[int]:
    try:
        payload = jwt.decode(state, settings.secret_key, algorithms=[ALGORITHM])
        if payload.get("type") == "oauth_state":
            return int(payload.get("sub"))
        return None
    except (JWTError, ValueError, TypeError):
        return None


# --------------------------------------------------------------------------- #
# Auth dependencies
# --------------------------------------------------------------------------- #


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    if is_revoked(token):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token revoked")
    payload = decode_token(token)
    if not payload or payload.get("type") != ACCESS_TOKEN_TYPE:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    try:
        user_id = int(payload.get("sub"))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive")
    return user


def get_current_user_id(current_user: User = Depends(get_current_user)) -> int:
    return current_user.id
