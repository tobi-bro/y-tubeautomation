"""Integration test for VideoProcessor FFmpeg splitting and encoding."""

import os
import shutil
import subprocess
import sys
import pytest
from app.services.video_processor import VideoProcessor, ClipResult

# Locate ffmpeg/ffprobe robustly (same discovery as VideoProcessor._find_executable)
_COMMON_ROOTS = [
    os.environ.get("PROGRAMFILES", r"C:\Program Files") if sys.platform == "win32" else "/usr",
    os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)") if sys.platform == "win32" else "/usr",
    os.path.expanduser("~/AppData/Local/Programs") if sys.platform == "win32" else "/usr/local",
]


def _find_ffmpeg(cmd: str) -> str:
    found = shutil.which(cmd)
    if found:
        return found
    if sys.platform == "win32":
        candidates = []
        for root in _COMMON_ROOTS:
            if not root:
                continue
            candidates.extend(
                [
                    os.path.join(root, "ShareX", f"{cmd}.exe"),
                    os.path.join(root, "ffmpeg", "bin", f"{cmd}.exe"),
                    os.path.join(root, "Gyan", "FFmpeg", "bin", f"{cmd}.exe"),
                ]
            )
        # Explicit project-bundled ffmpeg (Windows dev environment)
        project_tool = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "bin",
            "ffmpeg",
            "tools",
            f"{cmd}.exe",
        )
        candidates.append(project_tool)
        for cand in candidates:
            if cand and os.path.exists(cand):
                return cand
    raise FileNotFoundError(f"{cmd} not found on PATH or common install locations")


FFMPEG = _find_ffmpeg("ffmpeg")
FFPROBE = _find_ffmpeg("ffprobe")


@pytest.mark.asyncio
async def test_video_processor_split_and_aspect_fit(tmp_path):
    # 1. Create a synthetic test video (10s long, 16:9 1280x720 landscape, with audio tone)
    source_video = str(tmp_path / "test_input.mp4")
    out_dir = str(tmp_path / "clips_output")

    cmd = [
        FFMPEG,
        "-y",
        "-f", "lavfi",
        "-i", "testsrc=duration=10:size=1280x720:rate=25",
        "-f", "lavfi",
        "-i", "sine=frequency=1000:duration=10",
        "-c:v", "libx264",
        "-preset", "ultrafast",
        "-c:a", "aac",
        source_video,
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    assert os.path.exists(source_video)

    # 2. Process into 4-second clips (should yield Part 1: 0-4s, Part 2: 4-8s, Part 3: 8-10s remainder)
    processor = VideoProcessor()
    clips = await processor.process_video(
        input_path=source_video,
        output_dir=out_dir,
        clip_duration=4,
    )

    # Verify 3 consecutive parts created
    assert len(clips) == 3
    assert clips[0].part_number == 1
    assert clips[0].start_time == 0
    assert clips[0].end_time == 4

    assert clips[1].part_number == 2
    assert clips[1].start_time == 4
    assert clips[1].end_time == 8

    # Remainder segment must NOT be skipped!
    assert clips[2].part_number == 3
    assert clips[2].start_time == 8
    assert clips[2].end_time == 10

    # 3. Verify each clip output file exists and has 1080x1920 vertical resolution
    for clip in clips:
        assert os.path.exists(clip.file_path)
        assert os.path.exists(clip.thumbnail_path)

        # Inspect dimensions with ffprobe
        probe_cmd = [
            FFPROBE,
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,codec_name",
            "-of", "json",
            clip.file_path,
        ]
        res = subprocess.run(probe_cmd, capture_output=True, text=True, check=True)
        import json
        data = json.loads(res.stdout)
        stream = data["streams"][0]
        assert stream["width"] == 1080
        assert stream["height"] == 1920
        assert stream["codec_name"] == "h264"
