"""FastAPI dependencies: DB session, current user, rate limiting."""

from __future__ import annotations

from typing import Annotated, Optional

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.rate_limit import api_rate_limit, auth_rate_limit
from app.core.security import get_current_user
from app.database.session import get_db
from app.models.user import User

CurrentUser = Annotated[User, Depends(get_current_user)]
DBSession = Annotated[Session, Depends(get_db)]


def require_auth_rate_limit(request: Request) -> None:
    auth_rate_limit(request)


def require_api_rate_limit(request: Request, current_user: Optional[User] = None) -> None:
    api_rate_limit(request, current_user.id if current_user else None)
