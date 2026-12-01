"""Application configuration loaded from environment variables."""

from functools import lru_cache
import os
from pathlib import Path
from typing import List

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_FILE = (BACKEND_DIR / "tobi_shorts_studio.db").as_posix()
DEFAULT_STORAGE_DIR = str(BACKEND_DIR / "storage")


class Settings(BaseSettings):
    # Application
    app_name: str = "TOBI SHORTS STUDIO"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "replace-me-with-a-strong-random-secret-key"
    access_token_expire_minutes: int = 60

    # Server
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    frontend_url: str = "http://localhost:5173"

    # Database (SQLite)
    database_url: str = f"sqlite:///{DEFAULT_DB_FILE}"

    # File storage
    storage_dir: str = DEFAULT_STORAGE_DIR
    uploads_dir: str = str(BACKEND_DIR / "storage" / "uploads")
    clips_dir: str = str(BACKEND_DIR / "storage" / "clips")
    thumbnails_dir: str = str(BACKEND_DIR / "storage" / "thumbnails")
    max_upload_size_mb: int = 2000
    allowed_extensions: str = "mp4,mov,mkv,avi,webm"

    # FFmpeg
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"

    # Processing defaults
    default_clip_duration_seconds: int = 90
    output_width: int = 1080
    output_height: int = 1920
    max_concurrent_jobs: int = 2
    upload_interval_seconds: int = 60

    # YouTube / Google OAuth
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/auth/youtube/callback"
    youtube_scopes: str = (
        "https://www.googleapis.com/auth/youtube.upload "
        "https://www.googleapis.com/auth/youtube.readonly "
        "https://www.googleapis.com/auth/userinfo.email "
        "https://www.googleapis.com/auth/userinfo.profile"
    )
    youtube_api_service_name: str = "youtube"
    youtube_api_version: str = "v3"

    default_privacy_status: str = "private"
    default_hashtags: str = "#shorts #gaming #shortsvideo"

    @model_validator(mode="after")
    def resolve_paths(self) -> "Settings":
        # Ensure SQLite path is absolute to BACKEND_DIR if relative
        if self.database_url.startswith("sqlite:///./"):
            rel_file = self.database_url[len("sqlite:///./"):]
            self.database_url = f"sqlite:///{(BACKEND_DIR / rel_file).as_posix()}"
        elif self.database_url.startswith("sqlite:///") and not self.database_url.startswith("sqlite:////") and ":" not in self.database_url[10:13]:
            rel_file = self.database_url[len("sqlite:///"):]
            if not Path(rel_file).is_absolute():
                self.database_url = f"sqlite:///{(BACKEND_DIR / rel_file).as_posix()}"

        # Ensure storage paths are absolute to BACKEND_DIR if relative
        storage = Path(self.storage_dir)
        if not storage.is_absolute():
            storage = BACKEND_DIR / storage
            self.storage_dir = str(storage)

        for attr in ("uploads_dir", "clips_dir", "thumbnails_dir"):
            val = Path(getattr(self, attr))
            if not val.is_absolute():
                setattr(self, attr, str(BACKEND_DIR / val))

        return self

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()


def get_allowed_extensions() -> List[str]:
    return [ext.strip().lower() for ext in settings.allowed_extensions.split(",") if ext.strip()]


def get_youtube_scopes_list() -> List[str]:
    return settings.youtube_scopes.split()
