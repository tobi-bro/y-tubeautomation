"""Application settings routes."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import get_current_user
from app.database.session import get_db
from app.database import models


class SettingsResponse(BaseModel):
    default_clip_duration_seconds: int
    output_width: int
    output_height: int
    default_privacy_status: str
    auto_upload: bool
    default_hashtags: str
    upload_interval_seconds: int
    max_concurrent_jobs: int
    google_client_id: Optional[str] = None
    google_configured: bool = False
    google_redirect_uris: list[str] = []


class SettingsUpdate(BaseModel):
    default_clip_duration_seconds: Optional[int] = None
    default_privacy_status: Optional[str] = None
    auto_upload: Optional[bool] = None
    default_hashtags: Optional[str] = None
    upload_interval_seconds: Optional[int] = None
    max_concurrent_jobs: Optional[int] = None
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None


router = APIRouter(prefix="/api/settings", tags=["settings"])


def _get_setting(db: Session, user_id: int, key: str) -> Optional[models.AppSetting]:
    return (
        db.query(models.AppSetting)
        .filter(models.AppSetting.user_id == user_id, models.AppSetting.key == key)
        .first()
    )


@router.get("/", response_model=SettingsResponse)
def get_settings(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    def val(key: str, default):
        row = _get_setting(db, current_user.id, key)
        return row.value if row else default

    cid = val("google_client_id", settings.google_client_id) or ""
    csec = val("google_client_secret", settings.google_client_secret) or ""
    google_configured = bool(cid.strip() and csec.strip())

    return {
        "default_clip_duration_seconds": int(val("default_clip_duration_seconds", settings.default_clip_duration_seconds)),
        "output_width": settings.output_width,
        "output_height": settings.output_height,
        "default_privacy_status": val("default_privacy_status", settings.default_privacy_status),
        "auto_upload": val("auto_upload", "false").lower() == "true",
        "default_hashtags": val("default_hashtags", settings.default_hashtags),
        "upload_interval_seconds": int(val("upload_interval_seconds", settings.upload_interval_seconds)),
        "max_concurrent_jobs": int(val("max_concurrent_jobs", settings.max_concurrent_jobs)),
        "google_client_id": cid.strip() if cid else None,
        "google_configured": google_configured,
        "google_redirect_uris": [
            "http://localhost:8000/api/upload/youtube/callback",
            "http://localhost:8000/api/auth/youtube/callback",
        ],
    }


@router.put("/", response_model=SettingsResponse)
def update_settings(
    payload: SettingsUpdate,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        if value is None:
            continue
        row = _get_setting(db, current_user.id, key)
        str_value = str(value).lower() if isinstance(value, bool) else str(value)
        if row:
            row.value = str_value
        else:
            db.add(models.AppSetting(user_id=current_user.id, key=key, value=str_value))
    db.commit()
    return get_settings(current_user, db)
