"""Phase 6: Production hardening, logging redaction, storage, cleanup, downloader, and LLM tests."""

from __future__ import annotations

import io
import logging
import os
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone

import pytest

from app.core.structured_logging import SensitiveDataFilter, StructuredJsonFormatter, redact_sensitive
from app.models.clip import Clip, ClipStatus
from app.models.project import Project, ProjectStatus, SourceType
from app.models.source_video import SourceVideo, VideoStatus
from app.services.downloader import DownloadError, download_youtube_video, is_youtube_url
from app.services.llm_client import LLMClient, LLMError
from app.services.storage import LocalStorageBackend, S3StorageBackend, StorageError
from app.workers.cleanup_worker import cleanup_old_files


def test_log_redaction_strips_tokens_and_secrets():
    raw = (
        "Authorization: Bearer super_secret_token_123 "
        "jwt=eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxIn0.signature123 "
        "refresh_token=ref_abc client_secret=sec_xyz password=hunter2"
    )
    scrubbed = redact_sensitive(raw)
    assert "super_secret_token_123" not in scrubbed
    assert "signature123" not in scrubbed
    assert "ref_abc" not in scrubbed
    assert "sec_xyz" not in scrubbed
    assert "hunter2" not in scrubbed
    assert "[REDACTED]" in scrubbed

    filt = SensitiveDataFilter()
    rec = logging.LogRecord("test", logging.INFO, __file__, 1, "access_token=%s", ("my_tok",), None)
    assert filt.filter(rec) is True
    fmt = StructuredJsonFormatter().format(rec)
    assert "my_tok" not in fmt


def test_local_storage_backend_crud():
    with tempfile.TemporaryDirectory() as tmp:
        backend = LocalStorageBackend(base_dir=tmp)
        fd, src = tempfile.mkstemp(suffix=".mp4")
        os.write(fd, b"video-bytes")
        os.close(fd)
        try:
            saved = backend.save_file(src, "clips/test.mp4")
            assert os.path.exists(saved)
            assert backend.exists("clips/test.mp4")
            assert backend.get_url("clips/test.mp4") == "/storage/clips/test.mp4"
            assert "clips/test.mp4" in backend.list_keys("clips")

            backend.save_stream(io.BytesIO(b"thumb"), "thumbnails/t.jpg")
            assert backend.exists("thumbnails/t.jpg")
            assert backend.delete("clips/test.mp4") is True
            assert backend.exists("clips/test.mp4") is False
        finally:
            if os.path.exists(src):
                os.remove(src)


def test_s3_storage_backend_with_mock_client():
    calls = []

    class FakeS3:
        def upload_file(self, src, bucket, key):
            calls.append(("upload_file", bucket, key))

        def upload_fileobj(self, stream, bucket, key):
            calls.append(("upload_fileobj", bucket, key))

        def head_object(self, Bucket, Key):
            return {"ContentLength": 10}

        def delete_object(self, Bucket, Key):
            calls.append(("delete", Bucket, Key))

        def generate_presigned_url(self, op, Params, ExpiresIn):
            return f"https://s3.example/{Params['Bucket']}/{Params['Key']}"

        def list_objects_v2(self, Bucket, Prefix):
            return {"Contents": [{"Key": f"{Prefix}clip1.mp4"}]}

    with pytest.raises(StorageError):
        S3StorageBackend(bucket="", client=FakeS3())

    s3 = S3StorageBackend(bucket="tobi-bucket", client=FakeS3())
    fd, src = tempfile.mkstemp(suffix=".mp4")
    os.write(fd, b"data")
    os.close(fd)
    try:
        uri = s3.save_file(src, "clips/a.mp4")
        assert uri == "s3://tobi-bucket/clips/a.mp4"
        assert s3.save_stream(io.BytesIO(b"123"), "clips/b.mp4") == "s3://tobi-bucket/clips/b.mp4"
        assert s3.exists("clips/a.mp4") is True
        assert "tobi-bucket/clips/a.mp4" in s3.get_url("clips/a.mp4")
        assert s3.list_keys("clips/") == ["clips/clip1.mp4"]
        assert s3.delete("clips/a.mp4") is True
    finally:
        if os.path.exists(src):
            os.remove(src)


def test_disk_cleanup_removes_old_orphans_and_keeps_active(db_session):
    with tempfile.TemporaryDirectory() as tmp:
        active_path = os.path.join(tmp, "active.mp4")
        old_orphan = os.path.join(tmp, "old_orphan.mp4")
        fresh_orphan = os.path.join(tmp, "fresh_orphan.mp4")
        for p in (active_path, old_orphan, fresh_orphan):
            with open(p, "wb") as f:
                f.write(b"12345")

        proj = Project(
            user_id=1,
            name="Clean Proj",
            source_type=SourceType.upload,
            status=ProjectStatus.completed,
        )
        db_session.add(proj)
        db_session.commit()
        db_session.refresh(proj)

        sv = SourceVideo(
            project_id=proj.id,
            file_path=active_path,
            duration_seconds=30,
            status=VideoStatus.completed,
        )
        db_session.add(sv)
        db_session.commit()
        db_session.refresh(sv)

        clip = Clip(
            project_id=proj.id,
            source_video_id=sv.id,
            user_id=1,
            part_number=1,
            file_path=active_path,
            status=ClipStatus.generated,
        )
        db_session.add(clip)
        db_session.commit()

        # Make old_orphan 100 hours old
        old_ts = (datetime.now(timezone.utc) - timedelta(hours=100)).timestamp()
        os.utime(old_orphan, (old_ts, old_ts))

        stats = cleanup_old_files(db_session, retention_hours=72, storage_dir=tmp)
        assert stats["deleted_files"] == 1
        assert stats["freed_bytes"] == 5
        assert os.path.exists(active_path)
        assert not os.path.exists(old_orphan)
        assert os.path.exists(fresh_orphan)


def test_downloader_with_mocked_yt_dlp(monkeypatch):
    assert is_youtube_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ") is True
    assert is_youtube_url("https://youtu.be/dQw4w9WgXcQ") is True
    assert is_youtube_url("https://example.com/video.mp4") is False

    with tempfile.TemporaryDirectory() as tmp:
        class FakeYDL:
            def __init__(self, opts):
                self.opts = opts

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def extract_info(self, url, download=True):
                out = os.path.join(tmp, "dQw4w9WgXcQ.mp4")
                with open(out, "wb") as f:
                    f.write(b"\x00\x00\x00\x20ftypmp42")
                return {
                    "id": "dQw4w9WgXcQ",
                    "title": "Mocked Video",
                    "duration": 95,
                    "ext": "mp4",
                }

        fake_mod = types.ModuleType("yt_dlp")
        fake_mod.YoutubeDL = FakeYDL  # type: ignore[attr-defined]
        monkeypatch.setitem(sys.modules, "yt_dlp", fake_mod)

        res = download_youtube_video("https://youtu.be/dQw4w9WgXcQ", tmp)
        assert res.title == "Mocked Video"
        assert res.duration_seconds == 95
        assert os.path.exists(res.file_path)

        # Error handling
        class FailingYDL(FakeYDL):
            def extract_info(self, url, download=True):
                raise RuntimeError("network error")

        fake_mod.YoutubeDL = FailingYDL  # type: ignore[attr-defined]
        with pytest.raises(DownloadError):
            download_youtube_video("https://youtu.be/dQw4w9WgXcQ", tmp)


def test_llm_client_openai_and_anthropic_mocked(monkeypatch):
    class FakeResp:
        def __init__(self, status_code, payload):
            self.status_code = status_code
            self._payload = payload
            self.text = str(payload)

        def json(self):
            return self._payload

    def fake_post_openai(url, headers, json, timeout):
        return FakeResp(
            200,
            {"choices": [{"message": {"content": '[{"start": 0, "end": 30, "score": 88, "reason": "Hook"}]'}}]},
        )

    import app.services.llm_client as llm_mod

    monkeypatch.setattr(llm_mod.requests, "post", fake_post_openai)
    client = LLMClient(provider="openai", api_key="test-key")
    scored = client.score_segments([{"start": 0.0, "end": 30.0, "text": "Wait until the end!"}])
    assert scored[0]["score"] == 88
    assert scored[0]["reason"] == "Hook"

    def fake_post_anthropic(url, headers, json, timeout):
        return FakeResp(200, {"content": [{"text": "Anthropic reply"}]})

    monkeypatch.setattr(llm_mod.requests, "post", fake_post_anthropic)
    anth = LLMClient(provider="anthropic", api_key="ant-key")
    out = anth.chat([{"role": "system", "content": "sys"}, {"role": "user", "content": "hi"}])
    assert out == "Anthropic reply"

    no_key = LLMClient(provider="openai", api_key="")
    with pytest.raises(LLMError):
        no_key.chat([{"role": "user", "content": "hi"}])


def test_health_endpoint(client):
    res = client.get("/health")
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "ok"
    assert data["database"] is True
    assert "storage_backend" in data
    assert "ffmpeg" in data


def test_transcriber_with_mocked_faster_whisper(monkeypatch):
    import subprocess as sp_mod
    from app.services.transcriber import Transcriber, TranscriptionError

    class FakeWord:
        def __init__(self, word, start, end, probability=0.95):
            self.word = word
            self.start = start
            self.end = end
            self.probability = probability

    class FakeSeg:
        def __init__(self, start, end, text, words):
            self.start = start
            self.end = end
            self.text = text
            self.words = words

    class FakeInfo:
        language = "en"

    class FakeWhisperModel:
        def __init__(self, *args, **kwargs):
            pass

        def transcribe(self, path, **kwargs):
            segs = [
                FakeSeg(
                    0.0,
                    2.5,
                    "Wait for this!",
                    [FakeWord("Wait", 0.0, 0.5), FakeWord("for", 0.5, 1.0), FakeWord("this!", 1.0, 2.5)],
                )
            ]
            return iter(segs), FakeInfo()

    fake_fw = types.ModuleType("faster_whisper")
    fake_fw.WhisperModel = FakeWhisperModel  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "faster_whisper", fake_fw)

    def fake_ffmpeg_ok(cmd, capture_output=True, text=True):
        out_wav = cmd[-1]
        with open(out_wav, "wb") as wf:
            wf.write(b"RIFF\x24\x00\x00\x00WAVEfmt ")
        return sp_mod.CompletedProcess(cmd, 0, "", "")

    monkeypatch.setattr(sp_mod, "run", fake_ffmpeg_ok)

    fd, mp4 = tempfile.mkstemp(suffix=".mp4")
    os.write(fd, b"\x00\x00\x00\x20ftypmp42")
    os.close(fd)
    try:
        tr = Transcriber()
        result = tr.transcribe(mp4)
        assert result.language == "en"
        assert "Wait for this!" in result.text
        assert len(result.words) == 3
        assert len(result.segments) == 1

        # Verify FFmpeg failure raises TranscriptionError
        monkeypatch.setattr(
            sp_mod,
            "run",
            lambda cmd, **kw: sp_mod.CompletedProcess(cmd, 1, "", "ffmpeg failed"),
        )
        with pytest.raises(TranscriptionError):
            tr.transcribe(mp4)
    finally:
        if os.path.exists(mp4):
            os.remove(mp4)


def test_youtube_oauth_and_channel_mocked(monkeypatch):
    from app.services.youtube_uploader import YouTubeError, YouTubeUploader

    uploader = YouTubeUploader(client_id="cid", client_secret="csec", redirect_uri="http://localhost/cb")

    class FakeCreds:
        token = "acc-1"
        refresh_token = "ref-1"
        expiry = None
        scopes = ["https://www.googleapis.com/auth/youtube.upload"]

    class FakeFlow:
        redirect_uri = ""
        credentials = FakeCreds()

        def authorization_url(self, **kwargs):
            return ("https://accounts.google.com/o/oauth2/v2/auth?state=abc", "abc")

        def fetch_token(self, code=""):
            return None

    import app.services.youtube_uploader as yt_svc

    monkeypatch.setattr(yt_svc.Flow, "from_client_config", lambda *a, **k: FakeFlow())
    auth_url = uploader.get_authorization_url("state-1")
    assert "accounts.google.com" in auth_url

    tokens = uploader.exchange_code("code-1")
    assert tokens.access_token == "acc-1"
    assert tokens.refresh_token == "ref-1"

    class FakeChannelsRes:
        def list(self, **kwargs):
            return self

        def execute(self):
            return {
                "items": [
                    {
                        "id": "UC_XYZ",
                        "snippet": {
                            "title": "TOBI Channel",
                            "thumbnails": {"medium": {"url": "https://thumb.jpg"}},
                        },
                        "statistics": {"subscriberCount": "4200"},
                    }
                ]
            }

    class FakeYT:
        def channels(self):
            return FakeChannelsRes()

    monkeypatch.setattr(YouTubeUploader, "_build_client", lambda self, c: FakeYT())
    ch = uploader.get_channel(FakeCreds())
    assert ch["channel_id"] == "UC_XYZ"
    assert ch["subscriber_count"] == "4200"

    empty_uploader = YouTubeUploader(client_id="", client_secret="")
    empty_uploader.client_id = ""
    with pytest.raises(YouTubeError):
        empty_uploader.get_authorization_url("s")


def test_llm_client_error_paths(monkeypatch):
    import requests
    import app.services.llm_client as llm_mod

    class ErrResp:
        status_code = 500
        text = "server error"

    monkeypatch.setattr(llm_mod.requests, "post", lambda *a, **k: ErrResp())
    c = LLMClient(provider="openai", api_key="k")
    with pytest.raises(LLMError):
        c.chat([{"role": "user", "content": "hi"}])

    anth = LLMClient(provider="anthropic", api_key="k")
    with pytest.raises(LLMError):
        anth.chat([{"role": "user", "content": "hi"}])

    def raise_req(*a, **k):
        raise requests.ConnectionError("down")

    monkeypatch.setattr(llm_mod.requests, "post", raise_req)
    with pytest.raises(LLMError):
        c.chat([{"role": "user", "content": "hi"}])
    with pytest.raises(LLMError):
        anth.chat([{"role": "user", "content": "hi"}])

