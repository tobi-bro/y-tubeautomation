# TOBI SHORTS STUDIO

**Long Videos. Endless Shorts. Fully Automated.**

A production-ready YouTube Shorts automation platform. Paste a YouTube URL or upload a long video, and TOBI SHORTS STUDIO downloads/ingests it, transcribes word-level timestamps with Whisper, identifies the strongest hooks (or splits consecutively), renders 9:16 vertical `1080x1920` clips with burned-in animated captions, generates AI titles/descriptions/tags, lets you trim and edit inline, and automatically uploads or schedules Shorts to your YouTube channel via Google OAuth 2.0 & YouTube Data API v3.

---

## Architecture

```mermaid
flowchart LR
    U[Browser / React + Vite + TanStack Query] -->|/api & /storage| API[FastAPI API Server]
    API --> DB[(SQLite / PostgreSQL)]
    API --> ST[(Storage: Local Disk or S3)]
    API --> Q[Asyncio Worker / Celery + Redis]
    Q --> DL[yt-dlp Downloader]
    Q --> WH[Whisper Transcriber]
    Q --> LLM[LLM Client: OpenAI / Anthropic]
    Q --> FF[FFmpeg 9:16 + ASS Captions + OpenCV]
    Q --> YT[YouTube Data API v3 + OAuth 2.0]
    Q --> CL[Disk Cleanup Scheduler]
    API --> YT
```

---

## Tech Stack

- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, TanStack Query, Lucide Icons, Vitest + Testing Library, ESLint
- **Backend:** Python 3.11+, FastAPI, SQLAlchemy 2.0, Alembic, Pydantic v2, Structured JSON Logging (with token redaction)
- **Workers & Queue:** Asyncio background loops (dev) + Celery + Redis (Docker/production)
- **Video & AI:** FFmpeg, `ffprobe`, `yt-dlp`, `faster-whisper`, OpenCV face tracking, configurable OpenAI/Anthropic LLM client
- **YouTube Integration:** Google OAuth 2.0 (Fernet AES-256 encrypted tokens, auto-refresh), YouTube Data API v3 resumable uploads, daily 6 PM queue & custom scheduling
- **DevOps:** Docker, Docker Compose (`api`, `worker`, `redis`, `frontend`), GitHub Actions CI (`ruff`, `mypy`, `eslint`, `tsc`, `pytest --cov>=80%`, `vitest`)

---

## Quick Start (Local Development)

### Prerequisites
- **Node.js** 20+ and npm
- **Python** 3.11+
- **FFmpeg** 6.0+ (`ffmpeg` and `ffprobe` on `PATH`)

### 1. Backend Setup
```powershell
cd backend
py -m pip install -r requirements.txt
copy .env.example .env
# Edit .env and configure SECRET_KEY, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, LLM_API_KEY
```

Run database migrations (optional, tables also auto-initialize on startup):
```powershell
alembic upgrade head
```

Start the FastAPI API server:
```powershell
py -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend Setup
```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. Default seeded demo credentials:
- **Email:** `demo@tobishorts.studio`
- **Password:** `demo1234`

---

## Docker Compose (Production Stack)

```bash
cp backend/.env.example backend/.env
# Fill in SECRET_KEY, GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, LLM_API_KEY
docker compose up --build
```

Services launched:
- `frontend` (`http://localhost:5173`): Nginx serving production Vite bundle and proxying `/api` + `/storage` to `api`
- `api` (`http://localhost:8000`): FastAPI server with `/health` check
- `worker`: Celery worker + Beat scheduler running video jobs, scheduled YouTube uploads, daily 6 PM queue, and disk cleanup
- `redis`: Message broker & schedule backend

---

## API Reference

### Authentication (`/api/auth`)
- `POST /api/auth/register` — Register user (`email`, `password`, `name?`)
- `POST /api/auth/login` — OAuth2 password login (`access_token`, `refresh_token`)
- `POST /api/auth/refresh` — Rotate refresh & access tokens
- `POST /api/auth/logout` — Revoke refresh token
- `GET /api/auth/me` — Current user profile

### Projects & Processing (`/api/projects`, `/api/jobs`)
- `POST /api/projects` — Create project from YouTube `url` or uploaded `file`, with `mode` (`fixed` | `smart`), `clip_duration_seconds`, and `auto_generate`
- `GET /api/projects` — List user projects
- `GET /api/projects/{id}` — Get project details & latest job status
- `POST /api/projects/{id}/process` — Queue background transcription + FFmpeg job
- `GET /api/projects/{id}/clips` — List clips in a project
- `DELETE /api/projects/{id}` — Delete project and media files
- `GET /api/jobs` — List user jobs
- `GET /api/jobs/{id}` — Poll job progress (`0–100`) and status

### Clips & Export (`/api/clips`)
- `GET /api/clips` — List all clips (optional `?project_id=`)
- `GET /api/clips/{id}` — Get clip metadata & AI title options
- `PATCH /api/clips/{id}` — Update `title`, `description`, `tags`, `start_time`, `end_time`, `thumbnail_frame_seconds`
- `POST /api/clips/{id}/regenerate` — Regenerate AI `titles`, `description`, `tags`, or `thumbnail_frame`
- `GET /api/clips/{id}/file` / `/thumbnail` / `/download` — Stream MP4, thumbnail, or attachment download
- `POST /api/clips/download-zip` — Download selected `clip_ids` as a ZIP archive
- `DELETE /api/clips/{id}` — Delete clip and files

### YouTube & Scheduling (`/api/youtube`)
- `GET /api/youtube/connect` — Generate Google OAuth 2.0 authorization URL (`youtube.upload`, `youtube.readonly`)
- `GET /api/youtube/callback` & `/api/auth/youtube/callback` — Exchange code, store Fernet-encrypted tokens
- `GET /api/youtube/channel` — Connected channel metadata & subscriber count (auto-refreshes token if expired)
- `POST /api/youtube/disconnect` — Disconnect channel
- `POST /api/youtube/upload` — Resumable immediate or `scheduled_at` upload for `clip_ids`
- `POST /api/youtube/upload/retry` — Retry failed uploads
- `GET /api/youtube/uploads` / `DELETE /api/youtube/uploads/{id}` — Track upload history or cancel scheduled slot
- `GET /api/youtube/daily-queue` / `POST /api/youtube/daily-queue` — Configure daily auto-post queue (e.g. 6:00 PM UTC)

### Settings & Health
- `GET /api/settings` / `PUT /api/settings` — Caption style (`caption_font`, `caption_font_size`, `caption_color`, `caption_position`), clip defaults, and Google OAuth credentials
- `GET /health` — Database, FFmpeg/ffprobe, and storage readiness check

---

## Testing, Linting & CI

### Backend
```powershell
$env:TESTING="true"
$env:PYTHONPATH="backend"
py -m ruff check --config backend/pyproject.toml backend/app
py -m mypy --config-file backend/pyproject.toml backend/app
py -m pytest backend/app/tests --cov=app.services --cov-report=term-missing --cov-fail-under=80 -v
```

### Frontend
```powershell
npm --prefix frontend run lint
npm --prefix frontend exec tsc -- --noEmit
npm --prefix frontend test
npm --prefix frontend run build
```
