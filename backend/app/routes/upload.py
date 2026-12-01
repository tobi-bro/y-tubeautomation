"""YouTube connect (OAuth) and Short upload routes."""

from __future__ import annotations

import os
import secrets
from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.security import (
    get_current_user,
    encrypt_token,
    decrypt_token,
    create_oauth_state,
    decode_oauth_state,
)
from app.core.config import settings
from app.database.session import get_db
from app.database import models
from app.services.youtube_uploader import (
    YouTubeError,
    NotAuthenticatedError,
    YouTubeUploader,
)

router = APIRouter(prefix="/api/upload", tags=["upload"])


def _get_user_oauth_credentials(db: Session, user_id: int):
    """Retrieve Google OAuth client credentials from DB settings or environment."""
    cid_row = db.query(models.AppSetting).filter(
        models.AppSetting.user_id == user_id,
        models.AppSetting.key == "google_client_id"
    ).first()
    sec_row = db.query(models.AppSetting).filter(
        models.AppSetting.user_id == user_id,
        models.AppSetting.key == "google_client_secret"
    ).first()
    client_id = (cid_row.value if cid_row and cid_row.value else settings.google_client_id) or ""
    client_secret = (sec_row.value if sec_row and sec_row.value else settings.google_client_secret) or ""
    return client_id.strip(), client_secret.strip()


class ChannelResponse(BaseModel):
    connected: bool
    channel_id: Optional[str] = None
    channel_title: Optional[str] = None
    channel_thumbnail: Optional[str] = None
    subscriber_count: Optional[str] = None


class ConnectResponse(BaseModel):
    auth_url: str


class UploadRequest(BaseModel):
    short_ids: List[int]
    privacy_status: str = "private"
    auto: bool = False


class UploadResult(BaseModel):
    short_id: int
    status: str  # success | failed
    youtube_video_id: Optional[str] = None
    youtube_url: Optional[str] = None
    error: Optional[str] = None


class UploadResponse(BaseModel):
    results: List[UploadResult]


@router.get("/youtube/connect", response_model=ConnectResponse)
def youtube_connect(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    client_id, client_secret = _get_user_oauth_credentials(db, current_user.id)
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=400,
            detail="Google OAuth client credentials not set. Please enter your Google Client ID and Client Secret in Settings.",
        )
    uploader = YouTubeUploader(client_id=client_id, client_secret=client_secret)
    state = create_oauth_state(current_user.id)
    try:
        auth_url = uploader.get_authorization_url(state=state)
    except YouTubeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"auth_url": auth_url}


@router.get("/youtube/callback")
def youtube_callback(
    code: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    frontend_url = settings.frontend_url.rstrip("/")
    if error:
        return RedirectResponse(url=f"{frontend_url}/settings?error={error}")
    if not code or not state:
        return RedirectResponse(url=f"{frontend_url}/settings?error=missing_oauth_parameters")

    user_id = decode_oauth_state(state)
    if not user_id:
        return RedirectResponse(url=f"{frontend_url}/settings?error=invalid_or_expired_oauth_session")

    user = db.query(models.User).filter(models.User.id == user_id).first()
    if not user:
        return RedirectResponse(url=f"{frontend_url}/settings?error=user_not_found")

    client_id, client_secret = _get_user_oauth_credentials(db, user.id)
    uploader = YouTubeUploader(client_id=client_id, client_secret=client_secret)

    try:
        tokens = uploader.exchange_code(code)
    except Exception as exc:  # noqa: BLE001
        err_msg = str(exc).replace(" ", "_")
        return RedirectResponse(url=f"{frontend_url}/settings?error={err_msg}")

    # Fetch channel info to confirm access
    creds = YouTubeUploader.credentials_from_stored(
        access_token=tokens.access_token,
        refresh_token=tokens.refresh_token,
        expires_at=tokens.expires_at,
        scopes=tokens.scopes,
        client_id=client_id,
        client_secret=client_secret,
    )
    try:
        channel = uploader.get_channel(creds)
    except YouTubeError as exc:
        err_msg = str(exc).replace(" ", "_")
        return RedirectResponse(url=f"{frontend_url}/settings?error={err_msg}")

    # Encrypt tokens before storage
    enc_access = encrypt_token(tokens.access_token)
    enc_refresh = encrypt_token(tokens.refresh_token) if tokens.refresh_token else None

    # Deactivate existing accounts for this user to keep a single active connection
    db.query(models.YouTubeAccount).filter(
        models.YouTubeAccount.user_id == user.id
    ).update({"is_active": False})

    existing = (
        db.query(models.YouTubeAccount)
        .filter(models.YouTubeAccount.user_id == user.id)
        .filter(models.YouTubeAccount.channel_id == channel["channel_id"])
        .first()
    )
    if existing:
        existing.channel_title = channel["channel_title"]
        existing.channel_thumbnail = channel["channel_thumbnail"]
        existing.access_token = enc_access
        if enc_refresh:
            existing.refresh_token = enc_refresh
        existing.token_expires_at = tokens.expires_at
        existing.scopes = ",".join(tokens.scopes)
        existing.is_active = True
    else:
        account = models.YouTubeAccount(
            user_id=user.id,
            channel_id=channel["channel_id"],
            channel_title=channel["channel_title"],
            channel_thumbnail=channel["channel_thumbnail"],
            access_token=enc_access,
            refresh_token=enc_refresh,
            token_expires_at=tokens.expires_at,
            scopes=",".join(tokens.scopes),
            is_active=True,
        )
        db.add(account)
    db.commit()

    return RedirectResponse(url=f"{frontend_url}/settings?youtube=connected")


# Alias callback so both /api/upload/youtube/callback and /api/auth/youtube/callback work
auth_callback_router = APIRouter(prefix="/api/auth", tags=["auth"])


@auth_callback_router.get("/youtube/callback")
def auth_youtube_callback(
    code: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    return youtube_callback(code=code, state=state, error=error, db=db)


@router.post("/youtube/disconnect")
def youtube_disconnect(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accounts = (
        db.query(models.YouTubeAccount)
        .filter(models.YouTubeAccount.user_id == current_user.id)
        .all()
    )
    for account in accounts:
        account.is_active = False
    db.commit()
    return {"disconnected": True}


@router.get("/youtube/channel", response_model=ChannelResponse)
def youtube_channel(
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = (
        db.query(models.YouTubeAccount)
        .filter(models.YouTubeAccount.user_id == current_user.id)
        .filter(models.YouTubeAccount.is_active == True)  # noqa: E712
        .order_by(models.YouTubeAccount.connected_at.desc())
        .first()
    )
    if not account:
        return {"connected": False}
    return {
        "connected": True,
        "channel_id": account.channel_id,
        "channel_title": account.channel_title,
        "channel_thumbnail": account.channel_thumbnail,
        "subscriber_count": None,
    }


@router.post("/shorts", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED)
def upload_shorts(
    payload: UploadRequest,
    current_user=Depends(get_current_user),
    db: Session = Depends(get_db),
):
    account = (
        db.query(models.YouTubeAccount)
        .filter(models.YouTubeAccount.user_id == current_user.id)
        .filter(models.YouTubeAccount.is_active == True)  # noqa: E712
        .order_by(models.YouTubeAccount.connected_at.desc())
        .first()
    )
    if not account:
        raise HTTPException(
            status_code=400,
            detail="No connected YouTube account. Connect your channel first.",
        )

    client_id, client_secret = _get_user_oauth_credentials(db, current_user.id)
    creds = YouTubeUploader.credentials_from_stored(
        access_token=decrypt_token(account.access_token),
        refresh_token=decrypt_token(account.refresh_token) if account.refresh_token else None,
        expires_at=account.token_expires_at,
        scopes=[s for s in (account.scopes or "").split(",") if s],
        client_id=client_id,
        client_secret=client_secret,
    )

    uploader = YouTubeUploader(client_id=client_id, client_secret=client_secret)
    results: List[UploadResult] = []

    for short_id in payload.short_ids:
        short = db.query(models.Short).filter(
            models.Short.id == short_id,
            models.Short.user_id == current_user.id,
        ).first()
        if not short:
            results.append(UploadResult(short_id=short_id, status="failed", error="Short not found"))
            continue

        # Prevent duplicate uploads
        if short.youtube_video_id:
            results.append(
                UploadResult(
                    short_id=short_id,
                    status="success",
                    youtube_video_id=short.youtube_video_id,
                    youtube_url=short.youtube_url,
                    error="Already uploaded",
                )
            )
            continue

        if not short.file_path or not os.path.exists(short.file_path):
            results.append(UploadResult(short_id=short_id, status="failed", error="Short file missing"))
            continue

        title = short.title or f"Short Part {short.part_number}"
        description = short.description or ""
        hashtags = short.hashtags or ""

        try:
            short.status = models.ShortStatus.uploading
            db.commit()
            result = uploader.upload_video(
                creds=creds,
                file_path=short.file_path,
                title=title,
                description=description,
                hashtags=hashtags,
                privacy_status=payload.privacy_status,
            )
            short.youtube_video_id = result["youtube_video_id"]
            short.youtube_url = result["youtube_url"]
            short.status = models.ShortStatus.uploaded
            short.uploaded_at = datetime.now(timezone.utc)
            short.error_message = None

            history = models.UploadHistory(
                short_id=short.id,
                user_id=current_user.id,
                youtube_account_id=account.id,
                status="success",
                youtube_video_id=result["youtube_video_id"],
            )
            db.add(history)

            results.append(
                UploadResult(
                    short_id=short_id,
                    status="success",
                    youtube_video_id=result["youtube_video_id"],
                    youtube_url=result["youtube_url"],
                )
            )
        except (YouTubeError, NotAuthenticatedError) as exc:
            short.status = models.ShortStatus.failed
            short.error_message = str(exc)
            history = models.UploadHistory(
                short_id=short.id,
                user_id=current_user.id,
                youtube_account_id=account.id,
                status="failed",
                error_message=str(exc),
            )
            db.add(history)
            results.append(UploadResult(short_id=short_id, status="failed", error=str(exc)))
        except Exception as exc:  # noqa: BLE001
            short.status = models.ShortStatus.failed
            short.error_message = str(exc)
            history = models.UploadHistory(
                short_id=short.id,
                user_id=current_user.id,
                youtube_account_id=account.id,
                status="failed",
                error_message=str(exc),
            )
            db.add(history)
            results.append(UploadResult(short_id=short_id, status="failed", error=str(exc)))

    db.commit()
    return {"results": results}
