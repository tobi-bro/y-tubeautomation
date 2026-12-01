# TOBI SHORTS STUDIO

**Long Videos. Endless Shorts. Fully Automated.**

A complete YouTube Shorts automation platform. Import a YouTube video URL or upload your own MP4, and the system automatically splits it into consecutive 90-second vertical (9:16) Shorts, generates titles/descriptions/hashtags, and uploads them to your authorized YouTube channel via the YouTube Data API v3.

---

## Screenshots / Design

Premium dark gaming-inspired interface:
- Background: `#09090B`
- Cards: `#18181B`
- Primary: `#EF4444` (red)
- Secondary: `#A1A1AA`
- Text: `#FFFFFF`

Responsive desktop + mobile dashboard with smooth animations, video thumbnails, progress indicators, and Short cards.

---

## Project Structure

```
tobi-shorts-studio/
├── README.md
├── backend/
│   ├── .env.example            # Copy to .env and fill in your values
│   ├── requirements.txt        # Python dependencies
│   └── app/
│       ├── main.py             # FastAPI app + background job processor
│       ├── core/
│       │   ├── config.py       # Pydantic settings (env vars)
│       │   └── security.py     # bcrypt, JWT, Fernet token encryption
│       ├── database/
│       │   ├── session.py      # SQLAlchemy engine/session
│       │   └── models.py       # ORM models (User, YouTubeAccount, SourceVideo, Short, UploadHistory, ProcessingJob, AppSetting)
│       ├── routes/
│       │   ├── auth.py         # Register / login / me
│       │   ├── videos.py       # YouTube URL import + MP4 upload
│       │   ├── shorts.py       # Shorts CRUD, preview, download
│       │   ├── upload.py       # YouTube OAuth connect/callback + upload
│       │   ├── settings.py     # App settings
│       │   └── jobs.py         # Processing job status
│       └── services/
│           ├── downloader.py   # yt-dlp YouTube downloader
│           ├── video_processor.py   # FFmpeg splitter (9:16 vertical, blurred bg)
│           ├── metadata_generator.py # Titles/descriptions/hashtags
│           └── youtube_uploader.py   # Google OAuth + YouTube Data API v3 upload
│       └── storage/            # Created at runtime (uploads, clips, thumbnails)
└── frontend/
    ├── package.json
    ├── vite.config.ts          # Vite dev server + /api proxy to :8000
    ├── tailwind.config.js
    ├── index.html
    ├── tsconfig.json
    └── src/
        ├── main.tsx
        ├── index.css
        ├── lib/
        │   ├── api.ts          # Axios client + all endpoint functions
        │   └── utils.ts        # formatDuration, formatFileSize, helpers
        ├── hooks/
        │   └── useToast.ts
        ├── components/
        │   ├── Navbar.tsx
        │   ├── Layout.tsx
        │   ├── StatsCards.tsx
        │   ├── ShortCard.tsx
        │   └── Toast.tsx
        └── pages/
            ├── LoginPage.tsx
            ├── RegisterPage.tsx
            ├── DashboardPage.tsx
            ├── ImportPage.tsx
            ├── ShortsPage.tsx
            └── SettingsPage.tsx
```

---

## Prerequisites

- **Node.js** 18+ and npm
- **Python** 3.9+ (tested on 3.14)
- **FFmpeg** 6.0+ with `ffprobe` on your PATH

### Install FFmpeg (Windows)

```powershell
winget install Gyan.FFmpeg
```

Restart your terminal after installing so `ffmpeg` and `ffprobe` are on `PATH`. Verify:

```powershell
ffmpeg -version
ffprobe -version
```

---

## Backend Setup

1. Create and activate a virtual environment (recommended):

```powershell
cd backend
py -m venv .venv
.\.venv\Scripts\Activate.ps1
```

2. Install dependencies:

```powershell
py -m pip install -r requirements.txt
```

3. Copy `.env.example` to `.env` and fill in your values:

```powershell
copy .env.example .env
```

Then edit `.env` and set at minimum:
- `SECRET_KEY` — a strong random string
- `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` — from Google Cloud Console (see below)

### Google Cloud OAuth Setup

1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a new project (or select an existing one).
3. Enable the **YouTube Data API v3** for your project.
4. Go to **APIs & Services → Credentials** → **Create Credentials → OAuth client ID**.
   - Application type: **Web application**
   - Authorized redirect URIs:
     - `http://localhost:8000/api/upload/youtube/callback`
     - `http://localhost:8000/api/auth/youtube/callback`
5. You can copy the **Client ID** and **Client Secret** either:
   - Directly into the **Settings page** in the TOBI SHORTS STUDIO web app (saved securely in database).
   - Or into `backend/.env`:
     - `GOOGLE_CLIENT_ID=...`
     - `GOOGLE_CLIENT_SECRET=...`
6. Configure the OAuth consent screen (Internal or External with your email as a test user) and add scopes:
   - `.../auth/youtube.upload`
   - `.../auth/youtube.readonly`
7. In TOBI SHORTS STUDIO, go to **Settings** and click **Connect YouTube Channel**.

> **Security:** OAuth access/refresh tokens are encrypted at rest (AES-256 Fernet, keyed from `SECRET_KEY`) in SQLite. Google passwords are never stored. State tokens are cryptographically signed JWTs with expiration.

---

## Running the Application

### Backend (terminal 1)

```powershell
cd backend
py -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

The API is at `http://localhost:8000`. Health check: `http://localhost:8000/health`.

A default demo account is created automatically:
- Email: `demo@tobishorts.studio`
- Password: `demo1234`

### Frontend (terminal 2)

```powershell
cd frontend
npm install        # first time only
npm run dev        # starts Vite on http://localhost:5173
```

Open `http://localhost:5173`, sign in with the demo account (or register), and start importing videos.

---

## How It Works

### 1. Import
- **YouTube URL:** pasted link is validated and downloaded with `yt-dlp` (best MP4). You are responsible for owning/being authorized to process the video.
- **MP4 upload:** drag-and-drop or browse, validated for format and size (default max 2 GB), stored under `storage/uploads/`.

### 2. Processing (background job)
A background job (asyncio) splits the source video into consecutive 90-second segments using FFmpeg:
- The **final remainder segment is never skipped**.
- Original order is preserved.
- Output: vertical `1080x1920` MP4 (H.264 + AAC).
- **Aspect-fit with a blurred background** — no gameplay content is cropped by default.
- Original audio is preserved.
- A thumbnail is generated for each clip.

### 3. Metadata
Each clip gets an auto-generated title, description, and hashtags (editable before upload).

### 4. Upload
Connect your YouTube channel via Google OAuth 2.0. Then upload generated Shorts through the YouTube Data API v3 with:
- Title, description, hashtags
- Privacy status (Private / Unlisted / Public)
- Resumable chunked upload with retry on quota/network errors
- Duplicate upload prevention (stored YouTube video IDs)

### 5. Dashboard
Total videos processed, Shorts generated, uploaded, failed, queue status, and recent activity.

---

## Database

SQLite file `tobi_shorts_studio.db` (backend root). Tables:
- `users`
- `youtube_accounts` (encrypted OAuth tokens)
- `source_videos`
- `shorts`
- `upload_history`
- `processing_jobs`
- `app_settings`

Tables are created automatically on startup via SQLAlchemy `create_all`.

---

## Configuration (`.env`)

| Key | Default | Description |
|---|---|---|
| `SECRET_KEY` | (required) | App secret for JWT + token encryption |
| `FRONTEND_URL` | `http://localhost:5173` | CORS origin |
| `DATABASE_URL` | `sqlite:///./tobi_shorts_studio.db` | SQLite path |
| `MAX_UPLOAD_SIZE_MB` | `2000` | Max upload size |
| `ALLOWED_EXTENSIONS` | `mp4,mov,mkv,avi,webm` | Allowed video formats |
| `FFMPEG_PATH` / `FFPROBE_PATH` | `ffmpeg` / `ffprobe` | FFmpeg binaries |
| `DEFAULT_CLIP_DURATION_SECONDS` | `90` | Clip length |
| `OUTPUT_WIDTH` / `OUTPUT_HEIGHT` | `1080` / `1920` | Vertical 9:16 |
| `MAX_CONCURRENT_JOBS` | `2` | Parallel processing jobs |
| `UPLOAD_INTERVAL_SECONDS` | `60` | Delay between auto-uploads |
| `DEFAULT_PRIVACY_STATUS` | `private` | Upload privacy |
| `DEFAULT_HASHTAGS` | `#shorts #gaming #shortsvideo` | Default hashtags |
| `GOOGLE_CLIENT_ID` / `GOOGLE_CLIENT_SECRET` | (required for upload) | Google OAuth credentials |
| `GOOGLE_REDIRECT_URI` | `http://localhost:8000/api/upload/youtube/callback` | OAuth redirect |

---

## Security

- All input URLs validated (YouTube regex).
- File types and sizes restricted server-side.
- OAuth tokens encrypted at rest (Fernet); no passwords stored.
- API secrets in `.env`, never in frontend.
- No arbitrary server-side URL fetching (only yt-dlp on user-provided YouTube URLs).
- Protected endpoints require a valid JWT bearer token.

---

## Performance

Built to be lightweight for an 8 GB RAM Windows laptop:
- Background processing with configurable concurrency (`MAX_CONCURRENT_JOBS`).
- FFmpeg stream processing (no full video loaded into memory).
- SQLite (no separate database server).

---

## Testing

Backend:
```powershell
cd backend
py -m pytest
```

Frontend:
```powershell
cd frontend
npm run build   # type-checks + production build
```

---

## License

MIT
