"""Celery application & worker tasks backed by Redis (Phase 6)."""

from __future__ import annotations

import asyncio

from app.core.config import settings
from app.database.session import SessionLocal
from app.workers.cleanup_worker import cleanup_old_files
from app.workers.job_worker import _run_job
from app.workers.upload_worker import process_daily_queue, process_due_scheduled_uploads

try:
    from celery import Celery  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - optional in local dev without celery installed
    Celery = None  # type: ignore[assignment]


def create_celery_app():
    if Celery is None:
        return None
    app = Celery(
        "tobi_shorts_studio",
        broker=settings.redis_url,
        backend=settings.redis_url,
    )
    app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        beat_schedule={
            "process-scheduled-uploads": {
                "task": "tobi.process_scheduled_uploads",
                "schedule": 60.0,
            },
            "process-daily-queue": {
                "task": "tobi.process_daily_queue",
                "schedule": 60.0,
            },
            "cleanup-old-files": {
                "task": "tobi.cleanup_old_files",
                "schedule": float(settings.cleanup_interval_seconds),
            },
        },
    )
    return app


celery_app = create_celery_app()


if celery_app is not None:

    @celery_app.task(name="tobi.process_job")
    def process_job_task(job_id: int) -> None:
        asyncio.run(_run_job(job_id))

    @celery_app.task(name="tobi.process_scheduled_uploads")
    def run_scheduled_uploads_task() -> int:
        db = SessionLocal()
        try:
            return process_due_scheduled_uploads(db)
        finally:
            db.close()

    @celery_app.task(name="tobi.process_daily_queue")
    def run_daily_queue_task() -> int:
        db = SessionLocal()
        try:
            return process_daily_queue(db)
        finally:
            db.close()

    @celery_app.task(name="tobi.cleanup_old_files")
    def cleanup_old_files_task() -> dict:
        db = SessionLocal()
        try:
            return cleanup_old_files(db)
        finally:
            db.close()
