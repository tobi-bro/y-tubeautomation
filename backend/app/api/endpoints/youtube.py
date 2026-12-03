"""YouTube integration endpoints (Phase 4).

OAuth 2.0 connect/callback/disconnect/channel, resumable Shorts upload,
immediate or scheduled upload, retry on failure, upload history tracking,
quota handling, and a daily posting queue.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any, List, Optional
from urllib.parse import quote_plus

from croniter import croniter  # type: ignore
from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DBSession
from app.core.config import settings
from app.core.security import (
    create_oauth_state,
    decode_oauth_state,
    decrypt_token,
    encrypt_token,
)
from app.models.clip import Clip, ClipStatus
from app.models.setting import UserSetting
from app.models.upload_record import UploadRecord, UploadStatus
from app.models.user import User
from app.models.youtube_account import YouTubeAccount
from app.schemas.upload import (
    ChannelResponse,
    ConnectResponse,
    DailyQueueRequest,
    DailyQueueResponse,
    UploadRecordResponse,
    UploadRequest,
    UploadResponse,
)
from app.services.youtube_uploader import (
    NotAuthenticatedError,
    QuotaExceededError,
    YouTubeError,
    YouTubeUploader,
)

router = APIRouter(tags=["youtube"])


def _get_user_setting(db: Session, user_id: int, key: str) -> Optional[str]:
    row = (
        db.query(UserSetting)
        .filter(UserSetting.user_id == user_id, UserSetting.key == key)
        .first()
    )
    return row.value if row and row.value is not None else None


def _set_user_setting(db: Session, user_id: int, key: str, value: str) -> None:
    row = (
        db.query(UserSetting)
        .filter(UserSetting.user_id == user_id, UserSetting.key == key)
        .first()
    )
    if row:
        row.value = value
    else:
        db.add(UserSetting(user_id=user_id, key=key, value=value))


def _get_user_oauth_credentials(db: Session, user_id: int) -> tuple[str, str]:
    """Read Google OAuth credentials from per-user settings, falling back to env."""
    cid = _get_user_setting(db, user_id, "google_client_id") or settings.google_client_id or ""
    csec = _get_user_setting(db, user_id, "google_client_secret") or settings.google_client_secret or ""
    return cid.strip(), csec.strip()


def _get_active_account(db: Session, user_id: int) -> Optional[YouTubeAccount]:
    return (
        db.query(YouTubeAccount)
        .filter(YouTubeAccount.user_id == user_id)
        .filter(YouTubeAccount.is_active == True)  # noqa: E712
        .order_by(YouTubeAccount.created_at.desc())
        .first()
    )


def _build_creds(db: Session, account: YouTubeAccount) -> Optional[Any]:
    client_id, client_secret = _get_user_oauth_credentials(db, account.user_id)
    if not account.access_token:
        return None
    try:
        return YouTubeUploader.credentials_from_stored(
            access_token=decrypt_token(account.access_token),
            refresh_token=decrypt_token(account.refresh_token)
            if account.refresh_token
            else None,
            expires_at=account.token_expires_at,
            scopes=[s for s in (account.scopes or "").split(",") if s],
            client_id=client_id,
            client_secret=client_secret,
        )
    except Exception:
        return None


def _sync_refreshed_credentials(
    db: Session,
    account: YouTubeAccount,
    creds: Any,
    previous_token: Optional[str],
) -> None:
    """Persist refreshed access token & expiry back to SQLite encrypted with Fernet."""
    new_token = getattr(creds, "token", None)
    if new_token and new_token != previous_token:
        account.access_token = encrypt_token(new_token)
        expiry = getattr(creds, "expiry", None)
        if expiry is not None:
            account.token_expires_at = expiry
        db.commit()


def _normalize_utc_naive(dt: Optional[datetime]) -> Optional[datetime]:
    """Normalize a datetime to naive UTC for consistent SQLite storage/comparison."""
    if dt is None:
        return None
    if dt.tzinfo is not None:
        return dt.astimezone(timezone.utc).replace(tzinfo=None)
    return dt


def _get_daily_queued_clip_ids(db: Session, user_id: int) -> List[int]:
    """Return eligible generated clip IDs waiting for daily queue upload."""
    scheduled_ids = {
        row[0]
        for row in db.query(UploadRecord.clip_id)
        .filter(
            UploadRecord.user_id == user_id,
            UploadRecord.status.in_([UploadStatus.scheduled, UploadStatus.uploading]),
        )
        .all()
    }
    clips = (
        db.query(Clip)
        .filter(
            Clip.user_id == user_id,
            Clip.status == ClipStatus.generated,
            Clip.youtube_video_id.is_(None),
        )
        .order_by(Clip.created_at.asc(), Clip.part_number.asc())
        .all()
    )
    return [c.id for c in clips if c.id not in scheduled_ids]


def _execute_clip_upload(
    db: Session,
    uploader: Any,
    creds: Any,
    account: YouTubeAccount,
    clip: Clip,
    record: UploadRecord,
    privacy_status: str = "private",
) -> dict:
    """Upload a single clip, update Clip & UploadRecord, and persist refreshed tokens.

    Re-raises ``QuotaExceededError`` so callers can halt batch loops gracefully.
    """
    previous_token = getattr(creds, "token", None)
    clip.status = ClipStatus.uploading
    record.status = UploadStatus.uploading
    db.commit()

    try:
        result = uploader.upload_video(
            creds=creds,
            file_path=clip.file_path,
            title=clip.title or f"Short Part {clip.part_number}",
            description=clip.description or "",
            hashtags=clip.tags or "",
            privacy_status=privacy_status,
        )
        _sync_refreshed_credentials(db, account, creds, previous_token)

        clip.youtube_video_id = result["youtube_video_id"]
        clip.youtube_url = result["youtube_url"]
        clip.status = ClipStatus.uploaded
        clip.uploaded_at = datetime.now(timezone.utc)
        clip.error_message = None

        record.status = UploadStatus.success
        record.youtube_video_id = result["youtube_video_id"]
        record.youtube_url = result["youtube_url"]
        record.error_message = None
        db.commit()

        return {
            "clip_id": clip.id,
            "status": "success",
            "youtube_video_id": result["youtube_video_id"],
            "youtube_url": result["youtube_url"],
            "error": None,
        }
    except QuotaExceededError as exc:
        _sync_refreshed_credentials(db, account, creds, previous_token)
        clip.status = ClipStatus.failed
        clip.error_message = str(exc)
        record.status = UploadStatus.failed
        record.error_message = str(exc)
        db.commit()
        raise
    except (YouTubeError, NotAuthenticatedError) as exc:
        _sync_refreshed_credentials(db, account, creds, previous_token)
        clip.status = ClipStatus.failed
        clip.error_message = str(exc)
        record.status = UploadStatus.failed
        record.error_message = str(exc)
        db.commit()
        return {"clip_id": clip.id, "status": "failed", "error": str(exc)}
    except Exception as exc:  # noqa: BLE001
        clip.status = ClipStatus.failed
        clip.error_message = str(exc)
        record.status = UploadStatus.failed
        record.error_message = str(exc)
        db.commit()
        return {"clip_id": clip.id, "status": "failed", "error": str(exc)}


def _to_upload_record_response(record: UploadRecord) -> UploadRecordResponse:
    return UploadRecordResponse(
        id=record.id,
        clip_id=record.clip_id,
        status=record.status.value if hasattr(record.status, "value") else str(record.status),
        youtube_video_id=record.youtube_video_id,
        youtube_url=record.youtube_url,
        error_message=record.error_message,
        scheduled_at=record.scheduled_at.isoformat() if record.scheduled_at else None,
        created_at=str(record.created_at),
        updated_at=str(record.updated_at),
    )


# --------------------------------------------------------------------------- #
# OAuth connect / callback / disconnect / channel
# --------------------------------------------------------------------------- #
@router.get("/youtube/connect", response_model=ConnectResponse)
def youtube_connect(
    current_user: CurrentUser,
    db: DBSession,
):
    client_id, client_secret = _get_user_oauth_credentials(db, current_user.id)
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Google OAuth client credentials not configured.",
        )
    uploader = YouTubeUploader(client_id=client_id, client_secret=client_secret)
    state = create_oauth_state(current_user.id)
    try:
        auth_url = uploader.get_authorization_url(state=state)
    except YouTubeError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return {"auth_url": auth_url}


@router.get("/youtube/callback")
@router.get("/auth/youtube/callback")
def youtube_callback(
    code: Optional[str] = Query(None),
    state: Optional[str] = Query(None),
    error: Optional[str] = Query(None),
    db: DBSession = None,
):
    frontend_url = settings.frontend_url.rstrip("/")
    if error:
        return RedirectResponse(url=f"{frontend_url}/settings?error={quote_plus(error)}")
    if not code or not state:
        return RedirectResponse(url=f"{frontend_url}/settings?error=missing_oauth_parameters")

    user_id = decode_oauth_state(state)
    if not user_id:
        return RedirectResponse(
            url=f"{frontend_url}/settings?error=invalid_or_expired_oauth_session"
        )

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        return RedirectResponse(url=f"{frontend_url}/settings?error=user_not_found")

    client_id, client_secret = _get_user_oauth_credentials(db, user.id)
    uploader = YouTubeUploader(client_id=client_id, client_secret=client_secret)
    try:
        tokens = uploader.exchange_code(code)
    except Exception as exc:  # noqa: BLE001
        return RedirectResponse(url=f"{frontend_url}/settings?error={quote_plus(str(exc))}")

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
        return RedirectResponse(url=f"{frontend_url}/settings?error={quote_plus(str(exc))}")

    enc_access = encrypt_token(tokens.access_token)
    enc_refresh = encrypt_token(tokens.refresh_token) if tokens.refresh_token else None

    db.query(YouTubeAccount).filter(YouTubeAccount.user_id == user.id).update(
        {"is_active": False}
    )
    existing = (
        db.query(YouTubeAccount)
        .filter(YouTubeAccount.user_id == user.id)
        .filter(YouTubeAccount.channel_id == channel["channel_id"])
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
        account = YouTubeAccount(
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


@router.post("/youtube/disconnect")
def youtube_disconnect(
    current_user: CurrentUser,
    db: DBSession,
):
    db.query(YouTubeAccount).filter(YouTubeAccount.user_id == current_user.id).update(
        {"is_active": False}
    )
    db.commit()
    return {"disconnected": True}


@router.get("/youtube/channel", response_model=ChannelResponse)
def youtube_channel(
    current_user: CurrentUser,
    db: DBSession,
):
    account = _get_active_account(db, current_user.id)
    if not account:
        return {"connected": False}
    creds = _build_creds(db, account)
    subscriber_count = None
    if creds:
        client_id, client_secret = _get_user_oauth_credentials(db, current_user.id)
        previous_token = getattr(creds, "token", None)
        try:
            uploader = YouTubeUploader(client_id=client_id, client_secret=client_secret)
            creds = uploader.refresh_if_needed(creds)
            _sync_refreshed_credentials(db, account, creds, previous_token)
            channel = uploader.get_channel(creds)
            subscriber_count = channel.get("subscriber_count")
        except Exception:
            pass
    return {
        "connected": True,
        "channel_id": account.channel_id,
        "channel_title": account.channel_title,
        "channel_thumbnail": account.channel_thumbnail,
        "subscriber_count": subscriber_count,
    }


# --------------------------------------------------------------------------- #
# Upload (immediate or scheduled) & upload history tracking
# --------------------------------------------------------------------------- #
@router.get("/youtube/uploads", response_model=List[UploadRecordResponse])
def list_uploads(
    current_user: CurrentUser,
    db: DBSession,
    clip_id: Optional[int] = Query(None),
    upload_status: Optional[str] = Query(None, alias="status"),
):
    query = db.query(UploadRecord).filter(UploadRecord.user_id == current_user.id)
    if clip_id is not None:
        query = query.filter(UploadRecord.clip_id == clip_id)
    if upload_status is not None:
        try:
            st = UploadStatus(upload_status)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid upload status: {upload_status}",
            )
        query = query.filter(UploadRecord.status == st)
    records = query.order_by(UploadRecord.created_at.desc()).all()
    return [_to_upload_record_response(r) for r in records]


@router.delete("/youtube/uploads/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def cancel_scheduled_upload(
    record_id: int,
    current_user: CurrentUser,
    db: DBSession,
):
    record = (
        db.query(UploadRecord)
        .filter(UploadRecord.id == record_id, UploadRecord.user_id == current_user.id)
        .first()
    )
    if not record:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload record not found")
    if record.status not in (UploadStatus.scheduled, UploadStatus.pending):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only scheduled or pending uploads can be cancelled.",
        )
    clip = db.query(Clip).filter(Clip.id == record.clip_id).first()
    if clip and clip.status == ClipStatus.pending and not clip.youtube_video_id:
        clip.status = ClipStatus.generated
    db.delete(record)
    db.commit()
    return None


@router.post("/youtube/upload", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED)
def upload_shorts(
    payload: UploadRequest,
    current_user: CurrentUser,
    db: DBSession,
):
    account = _get_active_account(db, current_user.id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No connected YouTube account. Connect your channel first.",
        )

    creds = _build_creds(db, account)
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to build OAuth credentials. Re-connect your channel.",
        )

    client_id, client_secret = _get_user_oauth_credentials(db, current_user.id)
    uploader = YouTubeUploader(client_id=client_id, client_secret=client_secret)
    results: List[dict] = []
    scheduled_utc = _normalize_utc_naive(payload.scheduled_at)

    for clip_id in payload.clip_ids:
        clip = (
            db.query(Clip)
            .filter(Clip.id == clip_id, Clip.user_id == current_user.id)
            .first()
        )
        if not clip:
            results.append({"clip_id": clip_id, "status": "failed", "error": "Clip not found"})
            continue

        # Prevent duplicate uploads
        if clip.youtube_video_id:
            results.append(
                {
                    "clip_id": clip_id,
                    "status": "skipped",
                    "youtube_video_id": clip.youtube_video_id,
                    "youtube_url": clip.youtube_url,
                    "error": "Already uploaded",
                }
            )
            continue

        if not clip.file_path or not os.path.exists(clip.file_path):
            results.append({"clip_id": clip_id, "status": "failed", "error": "Clip file missing"})
            continue

        if scheduled_utc is not None:
            existing_sched = (
                db.query(UploadRecord)
                .filter(
                    UploadRecord.clip_id == clip.id,
                    UploadRecord.user_id == current_user.id,
                    UploadRecord.status == UploadStatus.scheduled,
                )
                .first()
            )
            if existing_sched:
                existing_sched.scheduled_at = scheduled_utc
                db.commit()
            else:
                record = UploadRecord(
                    clip_id=clip.id,
                    user_id=current_user.id,
                    youtube_account_id=account.id,
                    status=UploadStatus.scheduled,
                    scheduled_at=scheduled_utc,
                )
                db.add(record)
                clip.status = ClipStatus.pending
                db.commit()

            results.append(
                {
                    "clip_id": clip_id,
                    "status": "scheduled",
                    "youtube_video_id": None,
                    "youtube_url": None,
                    "error": None,
                }
            )
            continue

        record = UploadRecord(
            clip_id=clip.id,
            user_id=current_user.id,
            youtube_account_id=account.id,
            status=UploadStatus.pending,
        )
        db.add(record)
        db.commit()
        db.refresh(record)

        try:
            res_item = _execute_clip_upload(
                db=db,
                uploader=uploader,
                creds=creds,
                account=account,
                clip=clip,
                record=record,
                privacy_status=payload.privacy_status,
            )
            results.append(res_item)
        except QuotaExceededError as exc:
            results.append({"clip_id": clip_id, "status": "failed", "error": str(exc)})
            # Stop further uploads on quota exhaustion
            break

    return {"results": results}


@router.post("/youtube/upload/retry", response_model=UploadResponse, status_code=status.HTTP_202_ACCEPTED)
def retry_failed_uploads(
    current_user: CurrentUser,
    db: DBSession,
):
    account = _get_active_account(db, current_user.id)
    if not account:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No connected YouTube account.",
        )

    creds = _build_creds(db, account)
    if creds is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unable to build OAuth credentials. Re-connect your channel.",
        )

    client_id, client_secret = _get_user_oauth_credentials(db, current_user.id)
    uploader = YouTubeUploader(client_id=client_id, client_secret=client_secret)
    default_privacy = (
        _get_user_setting(db, current_user.id, "default_privacy_status")
        or settings.default_privacy_status
    )

    failed_records = (
        db.query(UploadRecord)
        .filter(UploadRecord.user_id == current_user.id)
        .filter(UploadRecord.status == UploadStatus.failed)
        .order_by(UploadRecord.created_at.desc())
        .all()
    )

    results: List[dict] = []
    seen_clip_ids: set[int] = set()

    for record in failed_records:
        if record.clip_id in seen_clip_ids:
            continue
        seen_clip_ids.add(record.clip_id)

        clip = (
            db.query(Clip)
            .filter(Clip.id == record.clip_id, Clip.user_id == current_user.id)
            .first()
        )
        if not clip or not clip.file_path or not os.path.exists(clip.file_path):
            results.append(
                {
                    "clip_id": record.clip_id,
                    "status": "failed",
                    "error": "Clip file missing",
                }
            )
            continue

        if clip.youtube_video_id:
            results.append(
                {
                    "clip_id": record.clip_id,
                    "status": "skipped",
                    "youtube_video_id": clip.youtube_video_id,
                    "youtube_url": clip.youtube_url,
                    "error": "Already uploaded",
                }
            )
            continue

        try:
            res_item = _execute_clip_upload(
                db=db,
                uploader=uploader,
                creds=creds,
                account=account,
                clip=clip,
                record=record,
                privacy_status=default_privacy,
            )
            results.append(res_item)
        except QuotaExceededError as exc:
            results.append({"clip_id": record.clip_id, "status": "failed", "error": str(exc)})
            break

    return {"results": results}


# --------------------------------------------------------------------------- #
# Daily queue (post one clip every day at a set time, default 6 PM)
# --------------------------------------------------------------------------- #
def _parse_cron_hm(cron_expr: str) -> tuple[int, int]:
    parts = cron_expr.split()
    minute = int(parts[0]) if len(parts) > 0 else 0
    hour = int(parts[1]) if len(parts) > 1 else 18
    return hour, minute


@router.get("/youtube/daily-queue", response_model=DailyQueueResponse)
def get_daily_queue(
    current_user: CurrentUser,
    db: DBSession,
):
    """Return the user's daily upload queue configuration and queued clip IDs."""
    enabled_val = _get_user_setting(db, current_user.id, "daily_queue_enabled") or "false"
    cron_expr = _get_user_setting(db, current_user.id, "daily_queue_cron") or "0 18 * * *"
    privacy = (
        _get_user_setting(db, current_user.id, "daily_queue_privacy")
        or settings.default_privacy_status
    )

    enabled = enabled_val.lower() == "true"
    hour, minute = _parse_cron_hm(cron_expr)

    next_run_at = None
    if enabled:
        try:
            base = datetime.now(timezone.utc)
            next_run_at = croniter(cron_expr, base).get_next(datetime).isoformat()
        except Exception:
            next_run_at = None

    return {
        "enabled": enabled,
        "hour": hour,
        "minute": minute,
        "privacy_status": privacy,
        "next_run_at": next_run_at,
        "queued_clip_ids": _get_daily_queued_clip_ids(db, current_user.id),
    }


@router.post("/youtube/daily-queue", response_model=DailyQueueResponse)
def set_daily_queue(
    payload: DailyQueueRequest,
    current_user: CurrentUser,
    db: DBSession,
):
    """Configure / enable the daily upload queue (one clip per day at HH:MM)."""
    cron_expr = f"{payload.minute} {payload.hour} * * *"
    try:
        base = datetime.now(timezone.utc)
        next_dt = croniter(cron_expr, base).get_next(datetime)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid schedule: {exc}",
        )

    was_enabled = (
        _get_user_setting(db, current_user.id, "daily_queue_enabled") or "false"
    ).lower() == "true"

    _set_user_setting(
        db, current_user.id, "daily_queue_enabled", "true" if payload.enabled else "false"
    )
    _set_user_setting(db, current_user.id, "daily_queue_cron", cron_expr)
    _set_user_setting(db, current_user.id, "daily_queue_privacy", payload.privacy_status)
    if payload.enabled and not was_enabled:
        _set_user_setting(db, current_user.id, "daily_queue_last_run", base.isoformat())
    db.commit()

    return {
        "enabled": payload.enabled,
        "hour": payload.hour,
        "minute": payload.minute,
        "privacy_status": payload.privacy_status,
        "next_run_at": next_dt.isoformat() if payload.enabled else None,
        "queued_clip_ids": _get_daily_queued_clip_ids(db, current_user.id),
    }
