"""Background upload scheduler & daily queue worker (Phase 4).

Executes:
1. Due scheduled uploads (``UploadRecord.status == UploadStatus.scheduled`` and
   ``scheduled_at <= utcnow``).
2. Daily queue uploads ("post one clip every day at 6 PM" via ``croniter``).
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone
from typing import Any, Callable, Optional

from croniter import croniter  # type: ignore
from sqlalchemy.orm import Session

from app.api.endpoints.youtube import (
    _build_creds,
    _execute_clip_upload,
    _get_active_account,
    _get_daily_queued_clip_ids,
    _get_user_oauth_credentials,
    _get_user_setting,
    _normalize_utc_naive,
    _set_user_setting,
)
from app.core.config import settings
from app.database.session import SessionLocal
from app.models.clip import Clip, ClipStatus
from app.models.setting import UserSetting
from app.models.upload_record import UploadRecord, UploadStatus
from app.services.youtube_uploader import QuotaExceededError, YouTubeUploader


def _default_uploader_factory(client_id: str, client_secret: str) -> YouTubeUploader:
    return YouTubeUploader(client_id=client_id, client_secret=client_secret)


def process_due_scheduled_uploads(
    db: Session,
    uploader_factory: Optional[Callable[[str, str], Any]] = None,
    now: Optional[datetime] = None,
) -> int:
    """Upload all scheduled records whose ``scheduled_at`` is due.

    Returns the number of clips successfully uploaded.
    """
    factory = uploader_factory or _default_uploader_factory
    now_naive = _normalize_utc_naive(now or datetime.now(timezone.utc))

    due_records = (
        db.query(UploadRecord)
        .filter(UploadRecord.status == UploadStatus.scheduled)
        .filter(UploadRecord.scheduled_at <= now_naive)
        .order_by(UploadRecord.scheduled_at.asc())
        .all()
    )

    uploaded_count = 0
    quota_exhausted_users: set[int] = set()

    for record in due_records:
        if record.user_id in quota_exhausted_users:
            continue

        clip = (
            db.query(Clip)
            .filter(Clip.id == record.clip_id, Clip.user_id == record.user_id)
            .first()
        )
        if not clip:
            record.status = UploadStatus.failed
            record.error_message = "Clip not found"
            db.commit()
            continue

        if clip.youtube_video_id:
            record.status = UploadStatus.success
            record.youtube_video_id = clip.youtube_video_id
            record.youtube_url = clip.youtube_url
            db.commit()
            continue

        if not clip.file_path or not os.path.exists(clip.file_path):
            clip.status = ClipStatus.failed
            clip.error_message = "Clip file missing"
            record.status = UploadStatus.failed
            record.error_message = "Clip file missing"
            db.commit()
            continue

        account = _get_active_account(db, record.user_id)
        if not account:
            clip.status = ClipStatus.failed
            clip.error_message = "No connected YouTube account."
            record.status = UploadStatus.failed
            record.error_message = "No connected YouTube account."
            db.commit()
            continue

        creds = _build_creds(db, account)
        if creds is None:
            clip.status = ClipStatus.failed
            clip.error_message = "Unable to build OAuth credentials."
            record.status = UploadStatus.failed
            record.error_message = "Unable to build OAuth credentials."
            db.commit()
            continue

        client_id, client_secret = _get_user_oauth_credentials(db, record.user_id)
        uploader = factory(client_id, client_secret)
        privacy = (
            _get_user_setting(db, record.user_id, "default_privacy_status")
            or settings.default_privacy_status
        )

        try:
            res = _execute_clip_upload(
                db=db,
                uploader=uploader,
                creds=creds,
                account=account,
                clip=clip,
                record=record,
                privacy_status=privacy,
            )
            if res.get("status") == "success":
                uploaded_count += 1
        except QuotaExceededError:
            quota_exhausted_users.add(record.user_id)

    return uploaded_count


def process_daily_queue(
    db: Session,
    uploader_factory: Optional[Callable[[str, str], Any]] = None,
    now: Optional[datetime] = None,
) -> int:
    """Process daily queue triggers (e.g., post one clip every day at 6 PM).

    Returns the number of clips uploaded.
    """
    factory = uploader_factory or _default_uploader_factory
    now_utc = now or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)

    enabled_rows = (
        db.query(UserSetting)
        .filter(UserSetting.key == "daily_queue_enabled")
        .filter(UserSetting.value == "true")
        .all()
    )

    uploaded_count = 0
    for row in enabled_rows:
        user_id = row.user_id
        cron_expr = _get_user_setting(db, user_id, "daily_queue_cron") or "0 18 * * *"
        privacy = (
            _get_user_setting(db, user_id, "daily_queue_privacy")
            or settings.default_privacy_status
        )
        last_run_str = _get_user_setting(db, user_id, "daily_queue_last_run")

        try:
            prev_trigger = croniter(cron_expr, now_utc).get_prev(datetime)
            if prev_trigger.tzinfo is None:
                prev_trigger = prev_trigger.replace(tzinfo=timezone.utc)
        except Exception:
            continue

        last_run: Optional[datetime] = None
        if last_run_str:
            try:
                last_run = datetime.fromisoformat(last_run_str)
                if last_run.tzinfo is None:
                    last_run = last_run.replace(tzinfo=timezone.utc)
            except ValueError:
                last_run = None

        if last_run is not None and last_run >= prev_trigger:
            continue

        queued_ids = _get_daily_queued_clip_ids(db, user_id)
        if not queued_ids:
            # Advance marker so empty queues don't back-fire unexpectedly later
            _set_user_setting(db, user_id, "daily_queue_last_run", now_utc.isoformat())
            db.commit()
            continue

        clip = db.query(Clip).filter(Clip.id == queued_ids[0]).first()
        if not clip or not clip.file_path or not os.path.exists(clip.file_path):
            continue

        account = _get_active_account(db, user_id)
        if not account:
            continue
        creds = _build_creds(db, account)
        if creds is None:
            continue

        client_id, client_secret = _get_user_oauth_credentials(db, user_id)
        uploader = factory(client_id, client_secret)

        record = UploadRecord(
            clip_id=clip.id,
            user_id=user_id,
            youtube_account_id=account.id,
            status=UploadStatus.pending,
            recurrence_cron=cron_expr,
        )
        db.add(record)
        db.commit()
        db.refresh(record)

        try:
            res = _execute_clip_upload(
                db=db,
                uploader=uploader,
                creds=creds,
                account=account,
                clip=clip,
                record=record,
                privacy_status=privacy,
            )
            if res.get("status") == "success":
                uploaded_count += 1
        except QuotaExceededError:
            pass
        finally:
            _set_user_setting(db, user_id, "daily_queue_last_run", now_utc.isoformat())
            db.commit()

    return uploaded_count


async def _upload_scheduler() -> None:
    """Long-running loop that runs due scheduled uploads and daily queue tasks."""
    while True:
        await asyncio.sleep(30)
        db = SessionLocal()
        try:
            await asyncio.to_thread(process_due_scheduled_uploads, db)
            await asyncio.to_thread(process_daily_queue, db)
        except Exception:  # noqa: BLE001
            pass
        finally:
            db.close()
