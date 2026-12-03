"""Phase 4: YouTube uploader unit tests (mocked API)."""

from __future__ import annotations

import os
import tempfile

import pytest
from google.auth.exceptions import RefreshError
from googleapiclient.errors import HttpError

from app.services.youtube_uploader import (
    NotAuthenticatedError,
    QuotaExceededError,
    YouTubeError,
    YouTubeUploader,
)


class FakeResponse:
    def __init__(self, status: int, reason: str = ""):
        self.status = status
        self.reason = reason


class FakeVideosResource:
    def __init__(self, request_obj=None):
        self.request_obj = request_obj
        self.last_insert_kwargs = None

    def insert(self, **kwargs):
        self.last_insert_kwargs = kwargs
        return self.request_obj


class FakeYouTubeClient:
    def __init__(self, request_obj=None):
        self._videos = FakeVideosResource(request_obj=request_obj)

    def videos(self):
        return self._videos


class FakeUploadRequest:
    """Simulates a googleapiclient resumable upload request."""

    def __init__(self, mode: str = "ok"):
        self.mode = mode
        self.calls = 0

    def next_chunk(self):
        self.calls += 1
        if self.mode == "ok":
            return (100, {"id": "dQw4w9WgXcQ"})
        if self.mode == "quota":
            content = b'{"error": {"errors": [{"reason": "quotaExceeded"}], "message": "Quota exceeded"}}'
            raise HttpError(FakeResponse(403, "Forbidden"), content)
        if self.mode == "retriable":
            if self.calls < 3:
                raise HttpError(FakeResponse(503, "Service Unavailable"), b"Service Unavailable")
            return (100, {"id": "retry_ok_id"})
        if self.mode == "network":
            if self.calls < 2:
                raise ConnectionError("Temporary reset")
            return (100, {"id": "net_ok_id"})
        if self.mode == "auth":
            raise HttpError(FakeResponse(401, "Unauthorized"), b"Unauthorized")
        raise YouTubeError("unknown")


def _make_temp_mp4() -> str:
    fd, path = tempfile.mkstemp(suffix=".mp4")
    os.write(fd, b"\x00\x00\x00\x20ftypmp42" + b"\x00" * 64)
    os.close(fd)
    return path


def test_upload_video_success(monkeypatch):
    uploader = YouTubeUploader(client_id="cid", client_secret="csec")
    fake_client = FakeYouTubeClient(FakeUploadRequest("ok"))

    monkeypatch.setattr(YouTubeUploader, "_build_client", lambda self, creds: fake_client)
    monkeypatch.setattr(YouTubeUploader, "refresh_if_needed", lambda self, c: c)

    path = _make_temp_mp4()
    try:
        result = uploader.upload_video(
            creds=object(),
            file_path=path,
            title="Test Short",
            description="desc",
            hashtags="#shorts #test",
            privacy_status="private",
        )
        assert result["youtube_video_id"] == "dQw4w9WgXcQ"
        assert "youtube.com/watch?v=" in result["youtube_url"]
        assert "media_body" in fake_client._videos.last_insert_kwargs
    finally:
        os.remove(path)


def test_upload_video_retries_on_503(monkeypatch):
    uploader = YouTubeUploader(client_id="cid", client_secret="csec")
    req = FakeUploadRequest("retriable")
    fake_client = FakeYouTubeClient(req)

    monkeypatch.setattr(YouTubeUploader, "_build_client", lambda self, creds: fake_client)
    monkeypatch.setattr(YouTubeUploader, "refresh_if_needed", lambda self, c: c)
    monkeypatch.setattr(YouTubeUploader, "_sleep_with_backoff", staticmethod(lambda r: None))

    path = _make_temp_mp4()
    try:
        result = uploader.upload_video(
            creds=object(),
            file_path=path,
            title="Retry Short",
            description="desc",
            hashtags="#shorts",
            privacy_status="unlisted",
        )
        assert result["youtube_video_id"] == "retry_ok_id"
        assert req.calls == 3
    finally:
        os.remove(path)


def test_upload_video_retries_on_network_error(monkeypatch):
    uploader = YouTubeUploader(client_id="cid", client_secret="csec")
    req = FakeUploadRequest("network")
    fake_client = FakeYouTubeClient(req)

    monkeypatch.setattr(YouTubeUploader, "_build_client", lambda self, creds: fake_client)
    monkeypatch.setattr(YouTubeUploader, "refresh_if_needed", lambda self, c: c)
    monkeypatch.setattr(YouTubeUploader, "_sleep_with_backoff", staticmethod(lambda r: None))

    path = _make_temp_mp4()
    try:
        result = uploader.upload_video(
            creds=object(),
            file_path=path,
            title="Net Retry Short",
            description="desc",
            hashtags="#shorts",
        )
        assert result["youtube_video_id"] == "net_ok_id"
        assert req.calls == 2
    finally:
        os.remove(path)


def test_upload_video_quota_exceeded(monkeypatch):
    uploader = YouTubeUploader(client_id="cid", client_secret="csec")
    fake_client = FakeYouTubeClient(FakeUploadRequest("quota"))

    monkeypatch.setattr(YouTubeUploader, "_build_client", lambda self, c: fake_client)
    monkeypatch.setattr(YouTubeUploader, "refresh_if_needed", lambda self, c: c)

    path = _make_temp_mp4()
    try:
        with pytest.raises(QuotaExceededError):
            uploader.upload_video(
                creds=object(),
                file_path=path,
                title="T",
                description="d",
                hashtags="#shorts",
                privacy_status="private",
            )
    finally:
        os.remove(path)


def test_upload_video_file_missing():
    uploader = YouTubeUploader(client_id="cid", client_secret="csec")
    with pytest.raises(YouTubeError):
        uploader.upload_video(
            creds=object(),
            file_path="/nonexistent/file.mp4",
            title="T",
            description="d",
            hashtags="#shorts",
        )


def test_title_under_100_chars():
    uploader = YouTubeUploader(client_id="cid", client_secret="csec")
    long_title = "A" * 200
    hashtags = "#shorts #test"
    result = uploader._finalize_title(long_title, hashtags)
    assert len(result) <= 100


def test_parse_tags_limit():
    uploader = YouTubeUploader(client_id="cid", client_secret="csec")
    tags = uploader._parse_tags("#a #b #c #d #e #f #g #h #i #j #k #l #m #n #o #p #q")
    assert len(tags) <= 15


def test_quota_error_detection(monkeypatch):
    uploader = YouTubeUploader(client_id="cid", client_secret="csec")
    req = FakeUploadRequest("quota")
    with pytest.raises(QuotaExceededError) as exc_info:
        uploader._resumable_upload(req)
    assert "quota" in str(exc_info.value).lower()


def test_not_authenticated_on_401(monkeypatch):
    uploader = YouTubeUploader(client_id="cid", client_secret="csec")
    fake_client = FakeYouTubeClient(FakeUploadRequest("auth"))

    monkeypatch.setattr(YouTubeUploader, "_build_client", lambda self, c: fake_client)
    monkeypatch.setattr(YouTubeUploader, "refresh_if_needed", lambda self, c: c)

    path = _make_temp_mp4()
    try:
        with pytest.raises(NotAuthenticatedError):
            uploader.upload_video(
                creds=object(),
                file_path=path,
                title="T",
                description="d",
                hashtags="#shorts",
            )
    finally:
        os.remove(path)


def test_refresh_if_needed_auto_refreshes_and_handles_failure():
    uploader = YouTubeUploader(client_id="cid", client_secret="csec")

    class FakeCreds:
        def __init__(self, valid, expired, refresh_token, fail=False):
            self.valid = valid
            self.expired = expired
            self.refresh_token = refresh_token
            self.token = "old_token"
            self.fail = fail
            self.refreshed = False

        def refresh(self, _req):
            if self.fail:
                raise RefreshError("invalid_grant")
            self.token = "new_access_token"
            self.valid = True
            self.expired = False
            self.refreshed = True

    c_ok = FakeCreds(valid=False, expired=True, refresh_token="ref_tok")
    out = uploader.refresh_if_needed(c_ok)
    assert out.refreshed is True
    assert out.token == "new_access_token"

    c_fail = FakeCreds(valid=False, expired=True, refresh_token="bad_ref", fail=True)
    with pytest.raises(NotAuthenticatedError):
        uploader.refresh_if_needed(c_fail)

    c_no_ref = FakeCreds(valid=False, expired=True, refresh_token=None)
    with pytest.raises(NotAuthenticatedError):
        uploader.refresh_if_needed(c_no_ref)
