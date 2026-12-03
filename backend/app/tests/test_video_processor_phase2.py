"""Phase 2: VideoProcessor integration tests with real FFmpeg."""

from __future__ import annotations

import json
import os
import subprocess

import pytest
from app.services.transcriber import WordTiming, TranscriptionResult
from app.services.video_processor import VideoProcessor


def _make_synthetic_video(path: str, seconds: int = 90) -> None:
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "lavfi", "-i", f"testsrc=duration={seconds}:size=640x360:rate=25",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
        "-c:v", "libx264", "-preset", "ultrafast",
        "-c:a", "aac", "-shortest", path,
    ]
    subprocess.run(cmd, check=True, capture_output=True)


def _ffprobe_dims(path: str):
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,codec_name",
        "-of", "json", path,
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return json.loads(res.stdout)["streams"][0]


@pytest.mark.asyncio
async def test_fixed_mode_vertical_9x16(tmp_path):
    source = str(tmp_path / "source.mp4")
    out_dir = str(tmp_path / "clips")
    _make_synthetic_video(source, seconds=90)

    processor = VideoProcessor()
    # min_clip_duration=30, overlap=2 → step=28: windows 0-30, 28-56, 56-84, 84-90
    clips = await processor.process_video(
        input_path=source,
        output_dir=out_dir,
        clip_duration=30,
        mode="fixed",
    )
    assert len(clips) == 4
    assert clips[0].start_time == 0
    assert clips[0].end_time == 30
    assert clips[-1].end_time == 90
    for clip in clips:
        assert os.path.exists(clip.file_path)
        st = _ffprobe_dims(clip.file_path)
        assert st["width"] == 1080
        assert st["height"] == 1920
        assert st["codec_name"] == "h264"


@pytest.mark.asyncio
async def test_fixed_mode_respects_overlap(tmp_path):
    source = str(tmp_path / "source.mp4")
    out_dir = str(tmp_path / "clips")
    _make_synthetic_video(source, seconds=60)

    processor = VideoProcessor()
    # duration=30, overlap=2 → step=28: windows 0-30, 28-58, 58-60
    clips = await processor.process_video(
        input_path=source,
        output_dir=out_dir,
        clip_duration=30,
        mode="fixed",
    )
    assert len(clips) == 3
    assert clips[0].start_time == 0
    # Overlap: second window starts before first ends (28 < 30).
    assert clips[1].start_time < clips[0].end_time


@pytest.mark.asyncio
async def test_smart_mode_falls_back_without_transcript(tmp_path):
    source = str(tmp_path / "source.mp4")
    out_dir = str(tmp_path / "clips")
    _make_synthetic_video(source, seconds=60)

    processor = VideoProcessor()
    clips = await processor.process_video(
        input_path=source,
        output_dir=out_dir,
        clip_duration=30,
        mode="smart",
        transcript=None,
    )
    assert len(clips) >= 1


@pytest.mark.asyncio
async def test_smart_mode_with_transcript_and_captions(tmp_path):
    source = str(tmp_path / "source.mp4")
    out_dir = str(tmp_path / "clips")
    _make_synthetic_video(source, seconds=60)

    transcript = TranscriptionResult(
        text="Hello world this is a test",
        language="en",
        words=[
            WordTiming(word="Hello", start=0.0, end=0.4),
            WordTiming(word="world", start=0.4, end=0.8),
            WordTiming(word="this", start=0.8, end=1.2),
            WordTiming(word="is", start=1.2, end=1.5),
            WordTiming(word="a", start=1.5, end=1.7),
            WordTiming(word="test", start=1.7, end=2.2),
        ],
    )

    processor = VideoProcessor()
    clips = await processor.process_video(
        input_path=source,
        output_dir=out_dir,
        clip_duration=30,
        mode="smart",
        transcript=transcript,
        source_duration=60.0,
    )
    assert len(clips) >= 1
    for clip in clips:
        assert os.path.exists(clip.file_path)
        st = _ffprobe_dims(clip.file_path)
        assert st["width"] == 1080
        assert st["height"] == 1920
        for w in clip.word_timestamps:
            assert 0.0 <= w.start <= clip.duration + 0.05
            assert 0.0 <= w.end <= clip.duration + 0.05
