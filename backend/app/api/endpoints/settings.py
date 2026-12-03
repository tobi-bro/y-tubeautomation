"""Application settings endpoints."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DBSession, require_api_rate_limit
from app.core.config import settings
from app.models.setting import UserSetting

router = APIRouter(tags=["settings"])


class SettingsResponse(BaseModel):
    default_clip_duration_seconds: int
    clip_mode: str = "fixed"
    output_width: int
    output_height: int
    default_privacy_status: str
    auto_upload: bool
    default_hashtags: str
    upload_interval_seconds: int
    max_concurrent_jobs: int
    caption_font: str = "Arial"
    caption_font_size: int = 48
    caption_color: str = "white"
    caption_position: str = "center"
    google_client_id: Optional[str] = None
    google_configured: bool = False
    google_redirect_uris: List[str] = []


class SettingsUpdate(BaseModel):
    default_clip_duration_seconds: Optional[int] = None
    clip_mode: Optional[str] = None
    default_privacy_status: Optional[str] = None
    auto_upload: Optional[bool] = None
    default_hashtags: Optional[str] = None
    upload_interval_seconds: Optional[int] = None
    max_concurrent_jobs: Optional[int] = None
    caption_font: Optional[str] = None
    caption_font_size: Optional[int] = None
    caption_color: Optional[str] = None
    caption_position: Optional[str] = None
    google_client_id: Optional[str] = None
    google_client_secret: Optional[str] = None


def _get_setting(db: Session, user_id: int, key: str) -> Optional[UserSetting]:
    return (
        db.query(UserSetting)
        .filter(UserSetting.user_id == user_id, UserSetting.key == key)
        .first()
    )


@router.get("/settings", response_model=SettingsResponse)
def get_settings(
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
):
    require_api_rate_limit(request, current_user)

    def val(key: str, default):
        row = _get_setting(db, current_user.id, key)
        return row.value if row else default

    cid = val("google_client_id", settings.google_client_id) or ""
    csec = val("google_client_secret", settings.google_client_secret) or ""

    return {
        "default_clip_duration_seconds": int(
            val("default_clip_duration_seconds", settings.default_clip_duration_seconds)
        ),
        "clip_mode": val("clip_mode", settings.clip_mode),
        "output_width": settings.output_width,
        "output_height": settings.output_height,
        "default_privacy_status": val(
            "default_privacy_status", settings.default_privacy_status
        ),
        "auto_upload": val("auto_upload", "false").lower() == "true",
        "default_hashtags": val("default_hashtags", settings.default_hashtags),
        "upload_interval_seconds": int(
            val("upload_interval_seconds", settings.upload_interval_seconds)
        ),
        "max_concurrent_jobs": int(val("max_concurrent_jobs", settings.max_concurrent_jobs)),
        "caption_font": val("caption_font", settings.caption_font),
        "caption_font_size": int(val("caption_font_size", settings.caption_font_size)),
        "caption_color": val("caption_color", settings.caption_color),
        "caption_position": val("caption_position", settings.caption_position),
        "google_client_id": cid.strip() if cid else None,
        "google_configured": bool(cid.strip() and csec.strip()),
        "google_redirect_uris": [
            settings.google_redirect_uri,
            "http://localhost:8000/api/youtube/callback",
        ],
    }


@router.put("/settings", response_model=SettingsResponse)
def update_settings(
    payload: SettingsUpdate,
    request: Request,
    current_user: CurrentUser,
    db: DBSession,
):
    require_api_rate_limit(request, current_user)
    updates = payload.model_dump(exclude_unset=True)
    for key, value in updates.items():
        if value is None:
            continue
        row = _get_setting(db, current_user.id, key)
        str_value = str(value).lower() if isinstance(value, bool) else str(value)
        if row:
            row.value = str_value
        else:
            db.add(UserSetting(user_id=current_user.id, key=key, value=str_value))
    db.commit()
    return get_settings(request, current_user, db)
