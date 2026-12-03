"""TOBI SHORTS STUDIO — FastAPI application entry point (Phase 6 production hardened).

Wires together:
- structured JSON logging with automatic token/secret redaction
- CORS configuration from environment variables
- global exception handlers (AppError, ValidationError, SQLAlchemyError, Exception)
- database session + init
- API routers: auth, projects, clips, jobs, settings, youtube
- background workers: job processor, upload scheduler, disk cleanup scheduler
- static file serving + enhanced /health probe
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import time
import uuid
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.endpoints import (
    auth,
    clips,
    jobs,
    projects,
    settings as settings_endpoints,
    youtube,
)
from app.core.config import get_cors_origins_list, settings
from app.core.exceptions import (
    AppError,
    app_error_handler,
    sqlalchemy_error_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.structured_logging import configure_logging
from app.core.security import get_current_user  # noqa: F401
from app.database.session import SessionLocal, verify_schema_up_to_date
from app.models import base  # noqa: F401
from app.services.storage import get_storage_backend
from app.workers.cleanup_worker import _cleanup_scheduler
from app.workers.job_worker import _job_processor
from app.workers.upload_worker import _upload_scheduler

configure_logging(settings.log_level)
logger = logging.getLogger("tobi_shorts_studio.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    task: Optional[asyncio.Task] = None
    upload_task: Optional[asyncio.Task] = None
    cleanup_task: Optional[asyncio.Task] = None

    if os.environ.get("TESTING", "").lower() != "true":
        if (
            settings.app_env.lower() == "production"
            and "replace-me" in settings.secret_key
        ):
            logger.warning("Default SECRET_KEY detected in production; set SECRET_KEY env var.")

        verify_schema_up_to_date()
        for directory in (
            settings.storage_dir,
            settings.uploads_dir,
            settings.clips_dir,
            settings.thumbnails_dir,
        ):
            os.makedirs(directory, exist_ok=True)

        db = SessionLocal()
        try:
            from app.models.user import User

            if not db.query(User).filter(User.email == "demo@tobishorts.studio").first():
                from app.core.security import hash_password

                demo = User(
                    email="demo@tobishorts.studio",
                    name="Demo User",
                    hashed_password=hash_password("demo1234"),
                )
                db.add(demo)
                db.commit()
        finally:
            db.close()

        task = asyncio.create_task(_job_processor())
        upload_task = asyncio.create_task(_upload_scheduler())
        cleanup_task = asyncio.create_task(_cleanup_scheduler())

    yield

    for bg_task in (task, upload_task, cleanup_task):
        if bg_task is not None:
            bg_task.cancel()


app = FastAPI(title=settings.app_name, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_cors_origins_list(),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def structured_request_logging(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    request.state.request_id = request_id
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        logger.exception(
            "Unhandled exception during %s %s (%.2fms)",
            request.method,
            request.url.path,
            duration_ms,
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": 500,
                "duration_ms": duration_ms,
            },
        )
        raise
    duration_ms = round((time.perf_counter() - start) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    # Log path/method/status only — never headers or tokens
    logger.info(
        "%s %s -> %s (%.2fms)",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
        },
    )
    return response


# Global exception handlers -> clean error envelope
app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(SQLAlchemyError, sqlalchemy_error_handler)
app.add_exception_handler(Exception, unhandled_exception_handler)

# Serve stored files (clips/thumbnails/uploads) for preview/download
os.makedirs(settings.storage_dir, exist_ok=True)
app.mount("/storage", StaticFiles(directory=settings.storage_dir), name="storage")

# Routers
app.include_router(auth.router, prefix="/api")
app.include_router(projects.router, prefix="/api")
app.include_router(clips.router, prefix="/api")
app.include_router(jobs.router, prefix="/api")
app.include_router(settings_endpoints.router, prefix="/api")
app.include_router(youtube.router, prefix="/api")


@app.get("/")
def root():
    return {"app": settings.app_name, "status": "ok"}


@app.get("/health")
def health():
    db_ok = False
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:  # noqa: BLE001
        db_ok = False
    finally:
        db.close()

    ffmpeg_ok = shutil.which(settings.ffmpeg_path) is not None
    ffprobe_ok = shutil.which(settings.ffprobe_path) is not None

    storage_ok = False
    try:
        get_storage_backend()
        storage_ok = os.path.isdir(settings.storage_dir)
    except Exception:  # noqa: BLE001
        storage_ok = False

    return {
        "status": "ok" if db_ok else "degraded",
        "database": db_ok,
        "ffmpeg": ffmpeg_ok,
        "ffprobe": ffprobe_ok,
        "storage_backend": settings.storage_backend,
        "storage_ok": storage_ok,
        "storage_dir": settings.storage_dir,
    }
