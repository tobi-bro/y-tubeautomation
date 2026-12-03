"""Application configuration loaded from environment variables.

All secrets come from environment variables only. Copy ``.env.example`` to
``.env`` for local development.
"""

from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
DEFAULT_DB_FILE = (BACKEND_DIR / "tobi_shorts_studio.db").as_posix()
DEFAULT_STORAGE_DIR = str(BACKEND_DIR / "storage")


class Settings(BaseSettings):
    # ------------------------------------------------------------------ #
    # Application
    # ------------------------------------------------------------------ #
    app_name: str = "TOBI SHORTS STUDIO"
    app_env: str = "development"
    debug: bool = True
    secret_key: str = "replace-me-with-a-strong-random-secret-key"
    access_token_expire_minutes: int = 60
    refresh_token_expire_days: int = 7

    # ------------------------------------------------------------------ #
    # Server & CORS
    # ------------------------------------------------------------------ #
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    frontend_url: str = "http://localhost:5173"
    cors_origins: str = ""  # comma-separated extra origins
    log_level: str = "INFO"

    # ------------------------------------------------------------------ #
    # Database (SQLite for dev; PostgreSQL via DATABASE_URL env var)
    # ------------------------------------------------------------------ #
    database_url: str = f"sqlite:///{DEFAULT_DB_FILE}"

    # ------------------------------------------------------------------ #
    # File storage & cleanup (local | s3)
    # ------------------------------------------------------------------ #
    storage_backend: str = "local"  # "local" or "s3"
    storage_dir: str = DEFAULT_STORAGE_DIR
    uploads_dir: str = str(BACKEND_DIR / "storage" / "uploads")
    clips_dir: str = str(BACKEND_DIR / "storage" / "clips")
    thumbnails_dir: str = str(BACKEND_DIR / "storage" / "thumbnails")
    max_upload_size_mb: int = 2000
    allowed_extensions: str = "mp4,mov,mkv,avi,webm"
    max_duration_seconds: int = 14400  # 4 hours max source duration

    s3_bucket: str = ""
    s3_region: str = "us-east-1"
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""

    cleanup_retention_hours: int = 72
    cleanup_interval_seconds: int = 3600

    # ------------------------------------------------------------------ #
    # FFmpeg
    # ------------------------------------------------------------------ #
    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"

    # ------------------------------------------------------------------ #
    # Processing defaults
    # ------------------------------------------------------------------ #
    default_clip_duration_seconds: int = 90
    output_width: int = 1080
    output_height: int = 1920
    max_concurrent_jobs: int = 2
    upload_interval_seconds: int = 60

    # ------------------------------------------------------------------ #
    # Rate limiting (sliding window, in-memory; Redis-ready in production)
    # ------------------------------------------------------------------ #
    rate_limit_enabled: bool = True
    rate_limit_requests: int = 60
    rate_limit_window_seconds: int = 60
    auth_rate_limit_requests: int = 10
    auth_rate_limit_window_seconds: int = 60

    # ------------------------------------------------------------------ #
    # Queue (Celery + Redis ready; Phase 1 uses an asyncio worker)
    # ------------------------------------------------------------------ #
    redis_url: str = "redis://localhost:6379/0"

    # ------------------------------------------------------------------ #
    # YouTube / Google OAuth 2.0
    # ------------------------------------------------------------------ #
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

    # ------------------------------------------------------------------ #
    # Clip processing modes
    # ------------------------------------------------------------------ #
    clip_mode: str = "fixed"  # "fixed" or "smart"
    clip_overlap_seconds: int = 2  # overlap between fixed clips
    min_clip_duration_seconds: int = 30
    max_clip_duration_seconds: int = 120

    # ------------------------------------------------------------------ #
    # Whisper transcription (faster-whisper)
    # ------------------------------------------------------------------ #
    whisper_model: str = "base"
    whisper_compute_type: str = "int8"  # int8 | float16 | float32
    whisper_language: str = ""  # empty = auto-detect

    # ------------------------------------------------------------------ #
    # LLM (provider configurable via env): openai | anthropic | generic
    # ------------------------------------------------------------------ #
    llm_provider: str = "openai"
    llm_api_key: str = ""
    llm_api_base: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_temperature: float = 0.3
    llm_max_tokens: int = 512

    # ------------------------------------------------------------------ #
    # AI metadata prompts (configurable via env)
    # ------------------------------------------------------------------ #
    metadata_title_prompt: str = (
        "You are a YouTube Shorts copywriter. Generate exactly 3 hook-driven title "
        "options for a Short clip. Each title MUST be under 100 characters. "
        "Focus on curiosity gaps, bold claims, or emotional hooks. "
        "Return a JSON array of 3 strings only."
    )
    metadata_description_prompt: str = (
        "You are a YouTube Shorts copywriter. Write a description for a Short clip "
        "based on the source title and transcript. Include relevant hashtags and "
        "always include #shorts. Keep it to 2-4 sentences. "
        "Return a JSON object with keys: description (string), hashtags (array of strings)."
    )
    metadata_tags_prompt: str = (
        "You are a YouTube Shorts tag generator. Generate 10-15 relevant tags "
        "for a Short clip based on its transcript and source title. "
        "Return a JSON array of tag strings only."
    )
    thumbnail_frame_prompt: str = (
        "You are a YouTube Shorts editor. Given a transcript with word timestamps, "
        "suggest ONE best timestamp (in seconds) for a thumbnail frame. "
        "Pick a moment with strong visual/emotional impact, ideally near a hook "
        "or expressive word. Return a JSON object with key: frame_seconds (number)."
    )

    # ------------------------------------------------------------------ #
    # Caption style
    # ------------------------------------------------------------------ #
    caption_font: str = "Arial"
    caption_font_size: int = 48
    caption_color: str = "white"
    caption_outline_color: str = "black"
    caption_outline_width: int = 2
    caption_position: str = "center"  # center | bottom | top
    caption_margin_v: int = 150  # vertical margin from bottom for "bottom"

    # ------------------------------------------------------------------ #
    # Optional enhancements
    # ------------------------------------------------------------------ #
    enable_face_tracking: bool = False
    enable_music_ducking: bool = False
    enable_watermark: bool = False
    watermark_text: str = "TOBI SHORTS STUDIO"
    enable_intro_outro: bool = False
    intro_path: str = ""
    outro_path: str = ""
    background_music_path: str = ""
    music_volume: float = 0.15

    @model_validator(mode="after")
    def resolve_paths(self) -> "Settings":
        # Ensure SQLite path is absolute to BACKEND_DIR if relative
        if self.database_url.startswith("sqlite:///./"):
            rel_file = self.database_url[len("sqlite:///./"):]
            self.database_url = f"sqlite:///{(BACKEND_DIR / rel_file).as_posix()}"
        elif self.database_url.startswith("sqlite:///") and not self.database_url.startswith("sqlite:////"):
            after = self.database_url[len("sqlite:///"):]
            if ":" not in after[:2] and not Path(after).is_absolute():
                self.database_url = f"sqlite:///{(BACKEND_DIR / after).as_posix()}"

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
        env_file=str(BACKEND_DIR / ".env"),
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


def get_cors_origins_list() -> List[str]:
    origins = [
        settings.frontend_url,
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    if settings.cors_origins:
        origins.extend(
            o.strip() for o in settings.cors_origins.split(",") if o.strip()
        )
    # Preserve order while deduplicating
    seen: set[str] = set()
    result: List[str] = []
    for o in origins:
        if o and o not in seen:
            seen.add(o)
            result.append(o)
    return result
