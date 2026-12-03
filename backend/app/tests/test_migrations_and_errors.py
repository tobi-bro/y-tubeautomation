"""Regression tests for Alembic migrations, startup schema checks, and 500 visibility."""

from __future__ import annotations

import logging
import os
import tempfile
from typing import Generator

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import BACKEND_DIR, settings
from app.database.session import get_db, verify_schema_up_to_date
from app.main import app


def _make_migrated_db() -> tuple[str, Config]:
    """Create a fresh temporary SQLite DB strictly via `alembic upgrade head`."""
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    db_url = f"sqlite:///{path.replace(os.sep, '/')}"

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")
    return path, cfg


def test_alembic_upgrade_head_and_four_endpoints_for_new_user(monkeypatch):
    """Build a fresh DB via Alembic migrations and verify all 4 previously-500 routes."""
    db_path, cfg = _make_migrated_db()
    db_url = cfg.get_main_option("sqlalchemy.url")
    assert db_url is not None

    migrated_engine = create_engine(
        db_url,
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
    try:
        # Startup schema check passes on freshly migrated DB
        verify_schema_up_to_date(migrated_engine)

        MigratedSessionLocal = sessionmaker(
            autocommit=False, autoflush=False, bind=migrated_engine
        )

        def _get_migrated_db() -> Generator[Session, None, None]:
            db = MigratedSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _get_migrated_db
        try:
            with TestClient(app) as client:
                reg = client.post(
                    "/api/auth/register",
                    json={"email": "migrated@tobi.studio", "password": "pw123456", "name": "New User"},
                )
                assert reg.status_code == 201, reg.text

                login = client.post(
                    "/api/auth/login",
                    data={"username": "migrated@tobi.studio", "password": "pw123456"},
                )
                assert login.status_code == 200, login.text
                headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

                # 1. GET /api/projects (empty state)
                r1 = client.get("/api/projects", headers=headers)
                assert r1.status_code == 200, r1.text
                assert r1.json() == []

                # 2. GET /api/clips (empty state)
                r2 = client.get("/api/clips", headers=headers)
                assert r2.status_code == 200, r2.text
                assert r2.json() == []

                # 3. GET /api/youtube/uploads (empty state)
                r3 = client.get("/api/youtube/uploads", headers=headers)
                assert r3.status_code == 200, r3.text
                assert r3.json() == []

                # 4. POST /api/projects (real multipart MP4 upload, no processing)
                fd_mp4, mp4_path = tempfile.mkstemp(suffix=".mp4")
                os.write(fd_mp4, b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 512)
                os.close(fd_mp4)
                try:
                    with open(mp4_path, "rb") as fh:
                        r4 = client.post(
                            "/api/projects",
                            data={"auto_generate": "false", "mode": "smart"},
                            files={"file": ("migrated_clip.mp4", fh, "video/mp4")},
                            headers=headers,
                        )
                    assert r4.status_code == 202, r4.text
                    created = r4.json()
                    assert created["clip_mode"] == "smart"
                    assert created["name"] == "migrated_clip"

                    # Cleanup uploaded copy created inside uploads_dir
                    r_del = client.delete(f"/api/projects/{created['id']}", headers=headers)
                    assert r_del.status_code == 204
                finally:
                    if os.path.exists(mp4_path):
                        os.remove(mp4_path)
        finally:
            app.dependency_overrides.pop(get_db, None)
    finally:
        migrated_engine.dispose()
        if os.path.exists(db_path):
            os.remove(db_path)


def test_verify_schema_fails_fast_on_empty_or_outdated_db():
    fd, path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    eng = create_engine(
        f"sqlite:///{path.replace(os.sep, '/')}",
        connect_args={"check_same_thread": False},
    )
    try:
        with pytest.raises(RuntimeError, match="out of date"):
            verify_schema_up_to_date(eng)
    finally:
        eng.dispose()
        if os.path.exists(path):
            os.remove(path)


def test_unhandled_500_logs_traceback_and_respects_env_mode(client, monkeypatch, caplog):
    from fastapi import APIRouter

    temp_router = APIRouter()

    @temp_router.get("/__test_boom")
    def _boom():
        raise RuntimeError("boom Bearer secret_tok_999")

    app.include_router(temp_router, prefix="/api")

    try:
        with caplog.at_level(logging.ERROR, logger="tobi_shorts_studio.errors"):
            # Dev mode: includes exception_type, redacted detail, and request_id
            monkeypatch.setattr(settings, "debug", True)
            monkeypatch.setattr(settings, "app_env", "development")
            with TestClient(app, raise_server_exceptions=False) as err_client:
                res_dev = err_client.get("/api/__test_boom", headers={"X-Request-ID": "req-dev-1"})
                assert res_dev.status_code == 500
                body = res_dev.json()["error"]
                assert body["request_id"] == "req-dev-1"
                assert body["exception_type"] == "RuntimeError"
                assert "secret_tok_999" not in body["detail"]
                assert "[REDACTED]" in body["detail"]

                # Prod mode: generic message + request_id only
                monkeypatch.setattr(settings, "debug", False)
                monkeypatch.setattr(settings, "app_env", "production")
                res_prod = err_client.get("/api/__test_boom", headers={"X-Request-ID": "req-prod-2"})
                assert res_prod.status_code == 500
                pbody = res_prod.json()["error"]
                assert pbody == {
                    "code": "internal_error",
                    "message": "An unexpected error occurred",
                    "request_id": "req-prod-2",
                }
        assert any("Unhandled exception (RuntimeError)" in rec.message for rec in caplog.records)
    finally:
        app.router.routes = [r for r in app.router.routes if getattr(r, "path", "") != "/api/__test_boom"]
