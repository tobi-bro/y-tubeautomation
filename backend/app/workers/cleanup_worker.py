"""Disk cleanup worker for temporary and expired media files (Phase 6)."""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Dict, Optional, Set

from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.session import SessionLocal
from app.models.clip import Clip
from app.models.source_video import SourceVideo, VideoStatus

logger = logging.getLogger(__name__)


def _active_referenced_paths(db: Session) -> Set[str]:
    """Return normalized absolute paths still actively referenced by Clips or active SourceVideos."""
    paths: Set[str] = set()
    for (p,) in db.query(Clip.file_path).filter(Clip.file_path.isnot(None)).all():
        if p:
            paths.add(os.path.abspath(p))
    for (p,) in db.query(Clip.thumbnail_path).filter(Clip.thumbnail_path.isnot(None)).all():
        if p:
            paths.add(os.path.abspath(p))
    for sv in (
        db.query(SourceVideo)
        .filter(SourceVideo.status.in_([VideoStatus.imported, VideoStatus.processing]))
        .all()
    ):
        if sv.file_path:
            paths.add(os.path.abspath(sv.file_path))
    return paths


def cleanup_old_files(
    db: Session,
    retention_hours: Optional[int] = None,
    storage_dir: Optional[str] = None,
    now: Optional[datetime] = None,
) -> Dict[str, int]:
    """Delete unreferenced temporary files & expired raw uploads older than ``retention_hours``.

    Returns ``{"deleted_files": int, "freed_bytes": int}``.
    """
    hours = retention_hours if retention_hours is not None else settings.cleanup_retention_hours
    base_dir = os.path.abspath(storage_dir or settings.storage_dir)
    if not os.path.exists(base_dir):
        return {"deleted_files": 0, "freed_bytes": 0}

    now_dt = now or datetime.now(timezone.utc)
    cutoff_ts = (now_dt - timedelta(hours=hours)).timestamp()
    active_paths = _active_referenced_paths(db)

    deleted_files = 0
    freed_bytes = 0

    for dirpath, _, filenames in os.walk(base_dir):
        for fname in filenames:
            full = os.path.abspath(os.path.join(dirpath, fname))
            if full in active_paths:
                continue
            try:
                stat = os.stat(full)
            except OSError:
                continue
            # Remove stale unreferenced files or stale tmp* artifacts
            is_tmp = fname.startswith("tmp") or fname.endswith((".part", ".ass"))
            if stat.st_mtime <= cutoff_ts or (is_tmp and stat.st_mtime <= (now_dt - timedelta(hours=1)).timestamp()):
                try:
                    os.remove(full)
                    deleted_files += 1
                    freed_bytes += stat.st_size
                except OSError:
                    pass

    if deleted_files > 0:
        logger.info(
            "Disk cleanup completed: deleted %d files (%d bytes)",
            deleted_files,
            freed_bytes,
        )
    return {"deleted_files": deleted_files, "freed_bytes": freed_bytes}


async def _cleanup_scheduler() -> None:
    """Periodic background cleanup loop."""
    while True:
        await asyncio.sleep(max(60, settings.cleanup_interval_seconds))
        db = SessionLocal()
        try:
            await asyncio.to_thread(cleanup_old_files, db)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Cleanup scheduler error: %s", exc)
        finally:
            db.close()
