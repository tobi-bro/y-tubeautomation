"""Video processing service using FFmpeg.

Splits source videos into consecutive 90-second vertical (9:16) Shorts
clips, preserving the original order and the final remainder segment.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import re
import shutil
import subprocess
import uuid
from dataclasses import dataclass
from typing import List, Optional

from app.core.config import settings


class FFmpegNotFoundError(RuntimeError):
    """Raised when ffmpeg or ffprobe is not available on the system."""


class VideoProcessingError(RuntimeError):
    """Raised when a video processing operation fails."""


@dataclass
class ClipResult:
    part_number: int
    start_time: float
    end_time: float
    duration: float
    file_path: str
    thumbnail_path: str


class VideoProcessor:
    """Encodes, splits, and thumbnails videos using FFmpeg / ffprobe."""

    def __init__(self) -> None:
        self.ffmpeg = settings.ffmpeg_path
        self.ffprobe = settings.ffprobe_path
        self.output_width = settings.output_width
        self.output_height = settings.output_height
        self.clip_duration = settings.default_clip_duration_seconds

    # ------------------------------------------------------------------ #
    # Setup / validation
    # ------------------------------------------------------------------ #
    def _find_executable(self, cmd: str, label: str) -> str:
        """Locate an executable: PATH, direct path, or common Windows locations."""
        # 1. Already an absolute path that exists
        if os.path.isabs(cmd) and os.path.exists(cmd):
            return cmd
        # 2. On PATH
        found = shutil.which(cmd)
        if found:
            return found
        # 3. Common Windows install locations
        candidates = []
        for root in (
            os.environ.get("PROGRAMFILES", r"C:\Program Files"),
            os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
            os.path.expanduser(r"~\AppData\Local\Programs"),
            os.path.expanduser(r"~\AppData\Local\Microsoft\WindowsApps"),
        ):
            if root:
                candidates.extend(
                    [
                        os.path.join(root, "ShareX", f"{cmd}.exe"),
                        os.path.join(root, "ffmpeg", "bin", f"{cmd}.exe"),
                        os.path.join(root, "Gyan", "FFmpeg", "bin", f"{cmd}.exe"),
                    ]
                )
        for cand in candidates:
            if cand and os.path.exists(cand):
                return cand
        raise FFmpegNotFoundError(
            f"{label} not found. Install FFmpeg and add it to PATH, or set "
            f"{label.upper()}_PATH in .env. See README.md for setup instructions."
        )

    def _ensure_ffmpeg(self) -> None:
        self.ffmpeg = self._find_executable(self.ffmpeg, "ffmpeg")
        self.ffprobe = self._find_executable(self.ffprobe, "ffprobe")

    def _duration(self, input_path: str) -> float:
        self._ensure_ffmpeg()
        # Prefer ffprobe for accurate duration
        try:
            cmd = [
                self.ffprobe,
                "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "format=duration",
                "-of", "json",
                input_path,
            ]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            data = json.loads(result.stdout)
            return float(data["format"]["duration"])
        except (FFmpegNotFoundError, subprocess.CalledProcessError, json.JSONDecodeError, KeyError, ValueError):
            # Fallback: parse ffmpeg -i stderr "Duration: HH:MM:SS.mmm"
            cmd = [self.ffmpeg, "-hide_banner", "-i", input_path]
            result = subprocess.run(cmd, capture_output=True, text=True)
            text = result.stderr or ""
            import re

            m = re.search(r"Duration:\s*(\d{2}):(\d{2}):(\d{2})\.(\d{2,3})", text)
            if not m:
                raise VideoProcessingError("Unable to determine video duration (ffprobe/ffmpeg failed).")
            h, mi, s, ms = m.groups()
            ms = int(ms.ljust(3, "0")[:3])
            return int(h) * 3600 + int(mi) * 60 + int(s) + ms / 1000.0


    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    async def process_video(
        self,
        input_path: str,
        output_dir: str,
        clip_duration: Optional[int] = None,
    ) -> List[ClipResult]:
        """Split ``input_path`` into consecutive vertical Short clips.

        Returns a list of :class:`ClipResult` in original order, including
        the final remainder segment (never skipped).
        """
        self._ensure_ffmpeg()
        os.makedirs(output_dir, exist_ok=True)

        duration = self._duration(input_path)
        if duration <= 0:
            raise VideoProcessingError("Unable to determine video duration.")

        clip_duration = clip_duration or self.clip_duration
        total_clips = math.ceil(duration / clip_duration)

        results: List[ClipResult] = []
        for index in range(total_clips):
            start = index * clip_duration
            end = min(start + clip_duration, duration)
            clip_duration_actual = end - start
            if clip_duration_actual <= 0:
                continue

            part_number = index + 1
            clip_name = f"part_{part_number:03d}.mp4"
            thumb_name = f"part_{part_number:03d}.jpg"
            clip_path = os.path.join(output_dir, clip_name)
            thumb_path = os.path.join(output_dir, thumb_name)

            await self._encode_clip(
                input_path=input_path,
                output_path=clip_path,
                start_time=start,
                duration=clip_duration_actual,
            )

            # Thumbnails are non-fatal: a failure here must not abort the whole job.
            thumb_path_resolved: Optional[str] = None
            try:
                await self._generate_thumbnail(
                    clip_path=clip_path,
                    output_path=thumb_path,
                    duration=clip_duration_actual,
                )
                thumb_path_resolved = thumb_path
            except Exception:
                thumb_path_resolved = None

            results.append(
                ClipResult(
                    part_number=part_number,
                    start_time=start,
                    end_time=end,
                    duration=round(clip_duration_actual, 3),
                    file_path=clip_path,
                    thumbnail_path=thumb_path_resolved or "",
                )
            )

        return results

    # ------------------------------------------------------------------ #
    # FFmpeg operations
    # ------------------------------------------------------------------ #
    async def _encode_clip(self, input_path: str, output_path: str, start_time: float, duration: float) -> None:
        """Encode a single vertical 9:16 clip preserving audio.

        Uses aspect-fit so no gameplay content is cropped by default. The
        video is scaled to fit within 1080x1920 and centered on a blurred
        background that fills the frame.
        """
        filter_complex = (
            f"[0:v]split=2[in_fg][in_bg];"
            f"[in_bg]scale={self.output_width}:{self.output_height}:force_original_aspect_ratio=increase,"
            f"crop={self.output_width}:{self.output_height},boxblur=20:5[bg];"
            f"[in_fg]scale={self.output_width}:{self.output_height}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v]"
        )

        cmd = [
            self.ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel", "error",
            "-ss", str(start_time),
            "-i", input_path,
            "-t", str(duration),
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-map", "0:a:0?",
            "-c:v", "libx264",
            "-preset", "medium",
            "-crf", "23",
            "-c:a", "aac",
            "-b:a", "128k",
            "-movflags", "+faststart",
            "-pix_fmt", "yuv420p",
            output_path,
        ]

        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise VideoProcessingError(
                f"FFmpeg encode failed for clip starting at {start_time}s: {stderr.decode(errors='ignore')}"
            )

    async def _generate_thumbnail(self, clip_path: str, output_path: str, duration: float = 1.0) -> None:
        """Generate a thumbnail from a meaningful timestamp of the clip."""
        seek = min(1.0, max(0.1, duration / 2.0))
        cmd = [
            self.ffmpeg,
            "-y",
            "-hide_banner",
            "-loglevel", "error",
            "-ss", f"{seek:.2f}",
            "-i", clip_path,
            "-vframes", "1",
            "-q:v", "2",
            output_path,
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0:
            # Thumbnails are non-fatal; log via exception but do not block pipeline
            raise VideoProcessingError(
                f"Thumbnail generation failed: {stderr.decode(errors='ignore')}"
            )
