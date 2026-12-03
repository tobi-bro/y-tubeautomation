"""Phase 4: YouTube endpoint API tests (mocked uploader)."""

from __future__ import annotations

import os
import tempfile
from datetime import datetime, timedelta, timezone


from app.models.clip import Clip, ClipStatus
from app.models.project import Project, ProjectStatus, SourceType
from app.models.source_video import SourceVideo, VideoStatus
from app.models.upload_record import UploadRecord, UploadStatus
from app.models.youtube_account import YouTubeAccount


def _make_file(path: str) -> None:
    with open(path, "wb") as f:
        f.write(b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 256)


def _setup_user_with_clip(db_session, user_id: int = 1):
    """Create project + source video + clip owned by user. Returns (clip, sv, path)."""
    proj = Project(
        user_id=user_id,
        name="Up Proj",
        source_type=SourceType.upload,
        status=ProjectStatus.imported,
    )
    db_session.add(proj)
    db_session.commit()
    db_session.refresh(proj)

    sv = SourceVideo(
        project_id=proj.id,
        file_path="storage/source.mp4",
        duration_seconds=60,
        status=VideoStatus.imported,
    )
    db_session.add(sv)
    db_session.commit()
    db_session.refresh(sv)

    fd, cpath = tempfile.mkstemp(suffix=".mp4")
    os.close(fd)
    _make_file(cpath)

    clip = Clip(
        project_id=proj.id,
        source_video_id=sv.id,
        user_id=user_id,
        part_number=1,
        start_time=0,
        end_time=30,
        duration_seconds=30,
        file_path=cpath,
        title="My Clip Title",
        description="My clip desc",
        tags="#shorts #test",
        status=ClipStatus.generated,
    )
    db_session.add(clip)
    db_session.commit()
    db_session.refresh(clip)
    return clip, sv, cpath


def _setup_youtube_account(db_session, user_id: int = 1):
    account = YouTubeAccount(
        user_id=user_id,
        channel_id="UC123456789",
        channel_title="Test Channel",
        channel_thumbnail=None,
        access_token="enc_access",
        refresh_token="enc_refresh",
        token_expires_at=None,
        scopes="https://www.googleapis.com/auth/youtube.upload",
        is_active=True,
    )
    db_session.add(account)
    db_session.commit()
    db_session.refresh(account)
    return account


class FakeUploader:
    """Mock YouTubeUploader for endpoint tests."""

    def __init__(self, client_id=None, client_secret=None, redirect_uri=None):
        self.upload_results = {}
        self.quota_exceeded_on = None
        self.auth_error_on = None

    def upload_video(
        self,
        creds,
        file_path,
        title,
        description,
        hashtags,
        privacy_status="private",
        scheduled_at=None,
    ):
        if self.quota_exceeded_on:
            from app.services.youtube_uploader import QuotaExceededError

            raise QuotaExceededError("quota exceeded")
        if self.auth_error_on:
            from app.services.youtube_uploader import NotAuthenticatedError

            raise NotAuthenticatedError("auth expired")
        return {
            "youtube_video_id": "yt_video_id_123",
            "youtube_url": "https://www.youtube.com/watch?v=yt_video_id_123",
        }


def test_upload_shorts_immediate(client, db_session, monkeypatch):
    client.post(
        "/api/auth/register",
        json={"email": "up1@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "up1@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    clip, _sv, cpath = _setup_user_with_clip(db_session)
    _setup_youtube_account(db_session)

    # Mock the uploader used in the endpoint module
    import app.api.endpoints.youtube as yt_mod

    fake = FakeUploader()
    monkeypatch.setattr(yt_mod, "YouTubeUploader", lambda *a, **k: fake)
    # _build_creds returns a fake creds object
    monkeypatch.setattr(yt_mod, "_build_creds", lambda db, account: object())

    try:
        res = client.post(
            "/api/youtube/upload",
            headers=headers,
            json={"clip_ids": [clip.id], "privacy_status": "private"},
        )
        assert res.status_code == 202, res.text
        data = res.json()
        assert data["results"][0]["status"] == "success"
        assert data["results"][0]["youtube_video_id"] == "yt_video_id_123"
    finally:
        if os.path.exists(cpath):
            os.remove(cpath)


def test_upload_shorts_scheduled(client, db_session, monkeypatch):
    client.post(
        "/api/auth/register",
        json={"email": "upsched@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "upsched@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    clip, _sv, cpath = _setup_user_with_clip(db_session)
    _setup_youtube_account(db_session)

    import app.api.endpoints.youtube as yt_mod

    fake = FakeUploader()
    monkeypatch.setattr(yt_mod, "YouTubeUploader", lambda *a, **k: fake)
    monkeypatch.setattr(yt_mod, "_build_creds", lambda db, account: object())

    future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
    try:
        res = client.post(
            "/api/youtube/upload",
            headers=headers,
            json={"clip_ids": [clip.id], "privacy_status": "private", "scheduled_at": future},
        )
        assert res.status_code == 202, res.text
        data = res.json()
        assert data["results"][0]["status"] == "scheduled"
    finally:
        if os.path.exists(cpath):
            os.remove(cpath)


def test_upload_shorts_quota_exceeded(client, db_session, monkeypatch):
    client.post(
        "/api/auth/register",
        json={"email": "upq@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "upq@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    clip, _sv, cpath = _setup_user_with_clip(db_session)
    _setup_youtube_account(db_session)

    import app.api.endpoints.youtube as yt_mod

    fake = FakeUploader()
    fake.quota_exceeded_on = True
    monkeypatch.setattr(yt_mod, "YouTubeUploader", lambda *a, **k: fake)
    monkeypatch.setattr(yt_mod, "_build_creds", lambda db, account: object())

    try:
        res = client.post(
            "/api/youtube/upload",
            headers=headers,
            json={"clip_ids": [clip.id], "privacy_status": "private"},
        )
        assert res.status_code == 202, res.text
        data = res.json()
        assert data["results"][0]["status"] == "failed"
        assert "quota" in data["results"][0]["error"].lower()
    finally:
        if os.path.exists(cpath):
            os.remove(cpath)


def test_upload_no_account(client, db_session):
    client.post(
        "/api/auth/register",
        json={"email": "upno@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "upno@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    res = client.post(
        "/api/youtube/upload",
        headers=headers,
        json={"clip_ids": [1], "privacy_status": "private"},
    )
    assert res.status_code == 400
    assert "account" in res.json()["detail"].lower()


def test_retry_failed_uploads(client, db_session, monkeypatch):
    client.post(
        "/api/auth/register",
        json={"email": "upr@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "upr@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    clip, _sv, cpath = _setup_user_with_clip(db_session)
    _setup_youtube_account(db_session)

    # Insert a failed upload record
    record = UploadRecord(
        clip_id=clip.id,
        user_id=1,
        youtube_account_id=1,
        status=UploadStatus.failed,
        error_message="previous failure",
    )
    db_session.add(record)
    db_session.commit()

    import app.api.endpoints.youtube as yt_mod

    fake = FakeUploader()
    monkeypatch.setattr(yt_mod, "YouTubeUploader", lambda *a, **k: fake)
    monkeypatch.setattr(yt_mod, "_build_creds", lambda db, account: object())

    try:
        res = client.post(
            "/api/youtube/upload/retry",
            headers=headers,
        )
        assert res.status_code == 202, res.text
        data = res.json()
        assert data["results"][0]["status"] == "success"
    finally:
        if os.path.exists(cpath):
            os.remove(cpath)


def test_daily_queue_get_set(client, db_session):
    client.post(
        "/api/auth/register",
        json={"email": "udq@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "udq@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Get default
    res = client.get("/api/youtube/daily-queue", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert data["enabled"] is False
    assert data["hour"] == 18
    assert data["minute"] == 0

    # Set daily queue at 6 PM
    res = client.post(
        "/api/youtube/daily-queue",
        headers=headers,
        json={"enabled": True, "hour": 18, "minute": 0, "privacy_status": "public"},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["enabled"] is True
    assert data["hour"] == 18
    assert data["minute"] == 0
    assert data["privacy_status"] == "public"
    assert data["next_run_at"] is not None

    # Disable
    res = client.post(
        "/api/youtube/daily-queue",
        headers=headers,
        json={"enabled": False, "hour": 18, "minute": 0, "privacy_status": "public"},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["enabled"] is False
    assert data["next_run_at"] is None


def test_oauth_connect_callback_channel_disconnect(client, db_session, monkeypatch):
    client.post(
        "/api/auth/register",
        json={"email": "oauth@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "oauth@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    # Store per-user OAuth credentials via settings
    res = client.put(
        "/api/settings",
        headers=headers,
        json={"google_client_id": "test-cid", "google_client_secret": "test-csec"},
    )
    assert res.status_code == 200
    assert res.json()["google_configured"] is True

    import app.api.endpoints.youtube as yt_mod
    from app.core.security import create_oauth_state, decrypt_token
    from app.services.youtube_uploader import OAuthTokens

    class MockOAuthUploader:
        def __init__(self, client_id=None, client_secret=None, redirect_uri=None):
            self.client_id = client_id
            self.client_secret = client_secret

        def get_authorization_url(self, state: str) -> str:
            return f"https://accounts.google.com/o/oauth2/v2/auth?state={state}"

        def exchange_code(self, code: str) -> OAuthTokens:
            return OAuthTokens(
                access_token="plain-access-1",
                refresh_token="plain-refresh-1",
                expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
                scopes=[
                    "https://www.googleapis.com/auth/youtube.upload",
                    "https://www.googleapis.com/auth/youtube.readonly",
                ],
            )

        def refresh_if_needed(self, creds):
            return creds

        def get_channel(self, creds):
            return {
                "channel_id": "UC_MOCK_99",
                "channel_title": "TOBI Gaming",
                "channel_thumbnail": "https://yt.example/thumb.jpg",
                "subscriber_count": "1200",
            }

    monkeypatch.setattr(yt_mod, "YouTubeUploader", MockOAuthUploader)
    monkeypatch.setattr(
        yt_mod.YouTubeUploader,
        "credentials_from_stored",
        classmethod(lambda cls, **kw: type("Creds", (), {"token": kw.get("access_token"), "expiry": kw.get("expires_at")})()),
        raising=False,
    )
    # Also attach static/classmethod onto MockOAuthUploader directly
    MockOAuthUploader.credentials_from_stored = classmethod(
        lambda cls, **kw: type("Creds", (), {"token": kw.get("access_token"), "expiry": kw.get("expires_at")})()
    )

    # 1. Connect URL
    res = client.get("/api/youtube/connect", headers=headers)
    assert res.status_code == 200
    assert "accounts.google.com" in res.json()["auth_url"]

    # 2. Callback (also test /api/auth/youtube/callback alias)
    state = create_oauth_state(1)
    res = client.get(
        f"/api/auth/youtube/callback?code=mock_code&state={state}",
        follow_redirects=False,
    )
    assert res.status_code == 307
    assert "youtube=connected" in res.headers["location"]

    # Tokens stored encrypted in DB (not plaintext)
    acct = db_session.query(YouTubeAccount).filter(YouTubeAccount.user_id == 1).first()
    assert acct is not None
    assert acct.access_token != "plain-access-1"
    assert acct.refresh_token != "plain-refresh-1"
    assert decrypt_token(acct.access_token) == "plain-access-1"
    assert decrypt_token(acct.refresh_token) == "plain-refresh-1"

    # 3. Channel endpoint
    res = client.get("/api/youtube/channel", headers=headers)
    assert res.status_code == 200
    assert res.json()["connected"] is True
    assert res.json()["channel_title"] == "TOBI Gaming"
    assert res.json()["subscriber_count"] == "1200"

    # 4. Disconnect endpoint
    res = client.post("/api/youtube/disconnect", headers=headers)
    assert res.status_code == 200
    assert res.json()["disconnected"] is True

    res = client.get("/api/youtube/channel", headers=headers)
    assert res.status_code == 200
    assert res.json()["connected"] is False


def test_scheduled_upload_and_daily_queue_workers(client, db_session, monkeypatch):
    client.post(
        "/api/auth/register",
        json={"email": "worker@tobi.studio", "password": "pw123456"},
    )
    login = client.post(
        "/api/auth/login",
        data={"username": "worker@tobi.studio", "password": "pw123456"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    clip1, _sv, cpath1 = _setup_user_with_clip(db_session, user_id=1)
    # Add a second clip for the daily queue
    fd2, cpath2 = tempfile.mkstemp(suffix=".mp4")
    os.close(fd2)
    _make_file(cpath2)
    clip2 = Clip(
        project_id=clip1.project_id,
        source_video_id=clip1.source_video_id,
        user_id=1,
        part_number=2,
        start_time=30,
        end_time=60,
        duration_seconds=30,
        file_path=cpath2,
        title="Second Clip",
        description="Second desc",
        tags="#shorts",
        status=ClipStatus.generated,
    )
    db_session.add(clip2)
    db_session.commit()
    db_session.refresh(clip2)

    _setup_youtube_account(db_session, user_id=1)

    import app.workers.upload_worker as uw_mod
    from app.core.security import encrypt_token

    # Store real encrypted access token on account so _build_creds succeeds
    acct = db_session.query(YouTubeAccount).filter(YouTubeAccount.user_id == 1).first()
    acct.access_token = encrypt_token("old_access")
    acct.refresh_token = encrypt_token("refresh_tok")
    db_session.commit()

    monkeypatch.setattr(uw_mod, "_build_creds", lambda db, account: type("Creds", (), {"token": "refreshed_access", "expiry": None})())

    uploaded_ids = []

    class WorkerFakeUploader:
        def upload_video(self, creds, file_path, title, description, hashtags, privacy_status="private", scheduled_at=None):
            vid_id = f"yt_{len(uploaded_ids) + 1}"
            uploaded_ids.append(vid_id)
            return {"youtube_video_id": vid_id, "youtube_url": f"https://www.youtube.com/watch?v={vid_id}"}

    try:
        # 1. Schedule clip1 in the past (due now)
        past = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()
        res = client.post(
            "/api/youtube/upload",
            headers=headers,
            json={"clip_ids": [clip1.id], "privacy_status": "private", "scheduled_at": past},
        )
        assert res.status_code == 202
        assert res.json()["results"][0]["status"] == "scheduled"

        # Check upload history endpoint
        hist = client.get("/api/youtube/uploads?status=scheduled", headers=headers)
        assert hist.status_code == 200
        assert len(hist.json()) == 1

        # Run scheduled worker
        count = uw_mod.process_due_scheduled_uploads(
            db_session, uploader_factory=lambda cid, csec: WorkerFakeUploader()
        )
        assert count == 1
        db_session.refresh(clip1)
        assert clip1.status == ClipStatus.uploaded
        assert clip1.youtube_video_id == "yt_1"

        # 2. Configure daily queue at 18:00 and run daily queue worker after 18:00
        res = client.post(
            "/api/youtube/daily-queue",
            headers=headers,
            json={"enabled": True, "hour": 18, "minute": 0, "privacy_status": "public"},
        )
        assert res.status_code == 200
        assert clip2.id in res.json()["queued_clip_ids"]

        # Simulate clock passing next 18:05 UTC trigger
        from croniter import croniter
        next_6pm = croniter("0 18 * * *", datetime.now(timezone.utc)).get_next(datetime)
        count_dq = uw_mod.process_daily_queue(
            db_session,
            uploader_factory=lambda cid, csec: WorkerFakeUploader(),
            now=next_6pm + timedelta(minutes=5),
        )
        assert count_dq == 1
        db_session.refresh(clip2)
        assert clip2.status == ClipStatus.uploaded
        assert clip2.youtube_video_id == "yt_2"

        # Running again in same day window should NOT upload twice
        count_dq2 = uw_mod.process_daily_queue(
            db_session,
            uploader_factory=lambda cid, csec: WorkerFakeUploader(),
            now=next_6pm + timedelta(minutes=10),
        )
        assert count_dq2 == 0
    finally:
        for p in (cpath1, cpath2):
            if os.path.exists(p):
                os.remove(p)
