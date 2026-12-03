"""Video processing service using FFmpeg and OpenCV (Phase 2).

Splits source videos into vertical (9:16) Shorts clips in two modes:

* ``fixed`` — consecutive N-second clips with a small overlap.
* ``smart`` — LLM-scored transcript segments cut at sentence boundaries.

Each clip is encoded to 1080x1920 with optional blurred-background fill,
center crop, or face-tracking crop, and word-by-word animated captions burned
in via ASS subtitles. Optional watermark and background-music ducking are
supported. All FFmpeg work runs in subprocesses so the caller's event loop
never blocks.
"""

from __future__ import annotations

import asyncio
import json
import math
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from typing import List, Optional

import cv2

from app.core.config import settings
from app.services.transcriber import TranscriptionResult, WordTiming


class FFmpegNotFoundError(RuntimeError):
    """Raised when ffmpeg or ffprobe is not available on the system."""


class VideoProcessingError(RuntimeError):
    """Raised when a video processing operation fails."""


@dataclass
class ClipWindow:
    start_time: float
    end_time: float
    score: int = 50
    reason: str = ""
    mode: str = "fixed"


@dataclass
class ClipResult:
    part_number: int
    start_time: float
    end_time: float
    duration: float
    file_path: str
    thumbnail_path: str
    score: int = 50
    reason: str = ""
    word_timestamps: List[WordTiming] = field(default_factory=list)


class VideoProcessor:
    """Encodes, splits, captions, and thumbnails videos using FFmpeg / OpenCV."""

    def __init__(self) -> None:
        self.ffmpeg = settings.ffmpeg_path
        self.ffprobe = settings.ffprobe_path
        self.output_width = settings.output_width
        self.output_height = settings.output_height
        self.clip_duration = settings.default_clip_duration_seconds
        self.overlap = settings.clip_overlap_seconds
        self._face_cascade = None

    # ------------------------------------------------------------------ #
    # Setup / validation
    # ------------------------------------------------------------------ #
    def _find_executable(self, cmd: str, label: str) -> str:
        if os.path.isabs(cmd) and os.path.exists(cmd):
            return cmd
        found = shutil.which(cmd)
        if found:
            return found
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
            cmd = [self.ffmpeg, "-hide_banner", "-i", input_path]
            result = subprocess.run(cmd, capture_output=True, text=True)
            m = re.search(r"Duration:\s*(\d{2}):(\d{2}):(\d{2})\.(\d{2,3})", result.stderr or "")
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
        mode: str = "fixed",
        transcript: Optional[TranscriptionResult] = None,
        source_duration: Optional[float] = None,
    ) -> List[ClipResult]:
        """Split ``input_path`` into vertical Short clips.

        ``mode`` is ``fixed`` (consecutive N-second clips with overlap) or
        ``smart`` (LLM-scored transcript segments cut at sentence boundaries).

        Returns a list of :class:`ClipResult` in playback order.
        """
        self._ensure_ffmpeg()
        os.makedirs(output_dir, exist_ok=True)

        duration = source_duration or self._duration(input_path)
        if duration <= 0:
            raise VideoProcessingError("Unable to determine video duration.")

        clip_duration = clip_duration or self.clip_duration
        clip_duration = max(settings.min_clip_duration_seconds,
                            min(clip_duration, settings.max_clip_duration_seconds))

        # ---- 1. Determine clip windows ----------------------------------- #
        if mode == "smart":
            if transcript is None:
                # Graceful fallback: no transcript → fixed windows.
                mode = "fixed"
                windows = self._fixed_windows(duration, clip_duration)
            else:
                windows = self._smart_windows(
                    transcript, duration, clip_duration
                )
        else:
            windows = self._fixed_windows(duration, clip_duration)

        if not windows:
            raise VideoProcessingError("No clip windows generated.")

        results: List[ClipResult] = []
        for index, win in enumerate(windows, start=1):
            part_number = index
            start = max(0.0, win.start_time)
            end = min(duration, win.end_time)
            actual_duration = end - start
            if actual_duration <= 0:
                continue

            clip_name = f"part_{part_number:03d}.mp4"
            thumb_name = f"part_{part_number:03d}.jpg"
            clip_path = os.path.join(output_dir, clip_name)
            thumb_path = os.path.join(output_dir, thumb_name)

            # Words falling within this clip (shifted to clip-relative time).
            clip_words = [
                WordTiming(
                    word=w.word,
                    start=max(0.0, w.start - start),
                    end=max(0.0, w.end - start),
                    confidence=w.confidence,
                )
                for w in (transcript.words if transcript else [])
                if w.start >= start - 0.05 and w.start <= end + 0.05
            ]

            try:
                await self._encode_clip_9x16(
                    input_path=input_path,
                    output_path=clip_path,
                    output_dir=output_dir,
                    start_time=start,
                    duration=actual_duration,
                    clip_words=clip_words,
                )
            except Exception as exc:  # noqa: BLE001
                raise VideoProcessingError(
                    f"Failed to encode clip {part_number}: {exc}"
                ) from exc

            # Thumbnail (non-fatal).
            thumb_path_resolved: Optional[str] = None
            try:
                await self._generate_thumbnail(
                    clip_path=clip_path,
                    output_path=thumb_path,
                    duration=actual_duration,
                )
                thumb_path_resolved = thumb_path
            except Exception:
                thumb_path_resolved = ""

            results.append(
                ClipResult(
                    part_number=part_number,
                    start_time=round(start, 3),
                    end_time=round(end, 3),
                    duration=round(actual_duration, 3),
                    file_path=clip_path,
                    thumbnail_path=thumb_path_resolved or "",
                    score=win.score,
                    reason=win.reason,
                    word_timestamps=clip_words,
                )
            )

        return results

    # ------------------------------------------------------------------ #
    # Window generation
    # ------------------------------------------------------------------ #
    def _fixed_windows(self, duration: float, clip_duration: int) -> List[ClipWindow]:
        windows: List[ClipWindow] = []
        step = clip_duration - self.overlap
        if step <= 0:
            step = clip_duration
        start = 0.0
        part = 1
        while start < duration - 0.5:
            end = min(start + clip_duration, duration)
            windows.append(
                ClipWindow(
                    start_time=start,
                    end_time=end,
                    score=50,
                    reason="fixed",
                    mode="fixed",
                )
            )
            start += step
            part += 1
        return windows

    def _smart_windows(
        self,
        transcript: TranscriptionResult,
        duration: float,
        target_duration: int,
    ) -> List[ClipWindow]:
        from app.services.highlighter import Highlighter

        segments = [
            {"start": s.start, "end": s.end, "text": s.text}
            for s in transcript.segments
        ]
        highlighter = Highlighter()
        chosen = highlighter.select_smart_clips(
            segments, duration, target_duration, max_clips=max(1, math.ceil(duration / target_duration))
        )
        windows = [
            ClipWindow(
                start_time=c["start"],
                end_time=c["end"],
                score=int(c.get("score", 50)),
                reason=c.get("reason", "smart"),
                mode="smart",
            )
            for c in chosen
        ]
        # Fallback: if LLM produced nothing useful, use fixed windows.
        if not windows:
            return self._fixed_windows(duration, target_duration)
        return windows

    # ------------------------------------------------------------------ #
    # FFmpeg operations
    # ------------------------------------------------------------------ #
    async def _encode_clip_9x16(
        self,
        input_path: str,
        output_path: str,
        output_dir: str,
        start_time: float,
        duration: float,
        clip_words: List[WordTiming],
    ) -> None:
        """Encode one vertical 9:16 clip with captions (and optional watermark)."""
        base_encoded = output_path + ".base.mp4"
        ass_path = output_path + ".ass"
        ass_written = False
        try:
            await self._encode_base(
                input_path=input_path,
                output_path=base_encoded,
                start_time=start_time,
                duration=duration,
            )

            # Build the filter chain for captions + optional watermark on top.
            vf_filters: List[str] = []
            W, H = self.output_width, self.output_height
            if clip_words:
                self._write_ass_subtitles(ass_path, clip_words)
                ass_written = True
                # Use a relative ass filename + cwd to avoid drive-letter
                # colons breaking FFmpeg's subtitles filter on Windows.
                ass_basename = os.path.basename(ass_path)
                vf_filters.append(f"subtitles={ass_basename}:original_size={W}x{H}")

            if settings.enable_watermark and settings.watermark_text:
                vf_filters.append(
                    f"drawtext=text='{self._escape_drawtext(settings.watermark_text)}':"
                    f"fontfile={settings.caption_font}:fontsize={max(20, settings.caption_font_size // 2)}:"
                    f"fontcolor=white@0.6:x=(w-text_w)/2:y=h-th-40"
                )

            if vf_filters:
                final_path = output_path + ".final.mp4"
                try:
                    await self._apply_filters(
                        input_path=base_encoded,
                        output_path=final_path,
                        vf_filters=vf_filters,
                        duration=duration,
                        cwd=output_dir,
                    )
                    os.replace(final_path, output_path)
                finally:
                    if os.path.exists(final_path):
                        try:
                            os.remove(final_path)
                        except OSError:
                            pass
            else:
                os.replace(base_encoded, output_path)
        finally:
            if os.path.exists(base_encoded):
                try:
                    os.remove(base_encoded)
                except OSError:
                    pass
            if ass_written and os.path.exists(ass_path):
                try:
                    os.remove(ass_path)
                except OSError:
                    pass

    async def _encode_base(
        self,
        input_path: str,
        output_path: str,
        start_time: float,
        duration: float,
    ) -> None:
        """Encode the base 9:16 clip (blur-fill / center-crop / face-track)."""
        filter_complex = self._base_filter_complex(input_path)
        cmd = [
            self.ffmpeg,
            "-y", "-hide_banner", "-loglevel", "error",
            "-ss", str(start_time),
            "-i", input_path,
            "-t", str(duration),
            "-filter_complex", filter_complex,
            "-map", "[v]",
            "-map", "0:a:0?",
            "-c:v", "libx264", "-preset", "medium", "-crf", "23",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart", "-pix_fmt", "yuv420p",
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
                f"FFmpeg base encode failed at {start_time}s: {stderr.decode(errors='ignore')}"
            )

    def _base_filter_complex(self, source_video_path: str) -> str:
        W, H = self.output_width, self.output_height
        if settings.enable_face_tracking:
            # Face-track crop: scale fg to fit, bias overlay toward the tracked face.
            face_x = self._detect_face_center_x(source_video_path)  # 0..1
            bias = (face_x - 0.5) * (W * 0.35)
            return (
                f"[0:v]split=2[fg][bg];"
                f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=25:7[bg];"
                f"[fg]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
                f"[bg][fg]overlay=(W-w)/2+{bias:.2f}:(H-h)/2[v]"
            )
        if self._should_center_crop():
            return (
                f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}[v]"
            )
        # Default: blurred-background fill (aspect-fit, no content cropped).
        return (
            f"[0:v]split=2[fg][bg];"
            f"[bg]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=20:5[bg];"
            f"[fg]scale={W}:{H}:force_original_aspect_ratio=decrease[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v]"
        )

    def _should_center_crop(self) -> bool:
        # Explicit center-crop only when face tracking is off and user opts in
        # via an env override. Default remains blurred-background fill.
        return os.getenv("TOBI_CENTER_CROP", "").lower() in ("1", "true", "yes")

    def _detect_face_center_x(self, source_video_path: str) -> float:
        """Sample frames and return the average face center x as 0..1.

        Falls back to 0.5 (center) if no face is found or OpenCV cascade
        cannot be loaded. Non-fatal.
        """
        if self._face_cascade is None:
            try:
                cascade_path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"  # type: ignore[attr-defined]
                self._face_cascade = cv2.CascadeClassifier(cascade_path)  # type: ignore[attr-defined]
            except Exception:
                return 0.5
        if self._face_cascade is None or self._face_cascade.empty():
            return 0.5
        if not os.path.exists(source_video_path):
            return 0.5

        cap = cv2.VideoCapture(source_video_path)
        if not cap.isOpened():
            return 0.5
        try:
            total = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
            fps = cap.get(cv2.CAP_PROP_FPS) or 0
            # Sample up to 12 frames spread across the video.
            if fps > 0 and total > 0:
                duration = total / fps
                sample_times = [duration * i / 11 for i in range(12)]
            else:
                sample_times = []
            xs: List[float] = []
            for t in sample_times:
                cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                faces = self._face_cascade.detectMultiScale(
                    gray, scaleFactor=1.1, minNeighbors=4, minSize=(40, 40)
                )
                if len(faces) == 0:
                    continue
                # Pick the largest face.
                x, y, w, h = max(faces, key=lambda r: r[2] * r[3])
                xs.append((x + w / 2) / frame.shape[1])
            if xs:
                return sum(xs) / len(xs)
        except Exception:
            pass
        finally:
            cap.release()
        return 0.5

    async def _apply_filters(
        self,
        input_path: str,
        output_path: str,
        vf_filters: List[str],
        duration: float,
        cwd: Optional[str] = None,
    ) -> None:
        vf = ",".join(vf_filters)
        cmd = [
            self.ffmpeg,
            "-y", "-hide_banner", "-loglevel", "error",
            "-i", input_path,
            "-t", str(duration),
            "-vf", vf,
            "-c:v", "libx264", "-preset", "medium", "-crf", "23",
            "-c:a", "copy",
            "-movflags", "+faststart", "-pix_fmt", "yuv420p",
            output_path,
        ]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=cwd,
        )
        _, stderr = await proc.communicate()
        if proc.returncode != 0:
            raise VideoProcessingError(
                f"FFmpeg filter pass failed: {stderr.decode(errors='ignore')}"
            )

    # ------------------------------------------------------------------ #
    # ASS subtitles (word-by-word animated captions)
    # ------------------------------------------------------------------ #
    @staticmethod
    def _format_ass_time(seconds: float) -> str:
        total_cs = int(round(seconds * 100))
        h = total_cs // 360000
        m = (total_cs % 360000) // 6000
        s = (total_cs % 6000) // 100
        cs = total_cs % 100
        return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

    @staticmethod
    def _ass_color(color_name: str) -> str:
        table = {
            "white": "&H00FFFFFF", "black": "&H00000000", "red": "&H000000FF",
            "green": "&H0000FF00", "blue": "&H00FF0000", "yellow": "&H0000FFFF",
            "cyan": "&H00FFFF00", "magenta": "&H00FF00FF",
        }
        key = color_name.strip().lower()
        if key in table:
            return table[key]
        # Accept hex #RRGGBB -> ASS &H00BBGGRR
        m = re.match(r"^#?([0-9a-fA-F]{2})([0-9a-fA-F]{2})([0-9a-fA-F]{2})$", color_name)
        if m:
            r, g, b = m.groups()
            return f"&H00{b}{g}{r}"
        return "&H00FFFFFF"

    @staticmethod
    def _write_ass_subtitles(ass_path: str, words: List[WordTiming]) -> None:
        align_map = {"center": 5, "bottom": 2, "top": 8}
        alignment = align_map.get(settings.caption_position, 5)
        margin_v = settings.caption_margin_v if settings.caption_position == "bottom" else 0
        primary = VideoProcessor._ass_color(settings.caption_color)
        outline = VideoProcessor._ass_color(settings.caption_outline_color)

        lines: List[str] = [
            "[Script Info]",
            "Title: TOBI SHORTS STUDIO",
            "ScriptType: v4.00+",
            "WrapStyle: 0",
            "ScaledBorderAndShadow: yes",
            "YCbCr Matrix: TV.709",
            "",
            "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
            (
                f"Style: Default,{settings.caption_font},{settings.caption_font_size},"
                f"{primary},&H000000FF,{outline},&H80000000,-1,0,0,0,100,100,0,0,"
                f"1,{settings.caption_outline_width},0,{alignment},50,50,{margin_v},1"
            ),
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
        for w in words:
            start = VideoProcessor._format_ass_time(w.start)
            end = VideoProcessor._format_ass_time(w.end)
            text = w.word.replace("{", "\\{").replace("}", "\\}").replace(",", "\\,")
            lines.append(
                f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}"
            )
        with open(ass_path, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    @staticmethod
    def _escape_drawtext(text: str) -> str:
        return text.replace("'", "\\'").replace(":", "\\:")

    async def _generate_thumbnail(
        self, clip_path: str, output_path: str, duration: float = 1.0
    ) -> None:
        seek = min(1.0, max(0.1, duration / 2.0))
        cmd = [
            self.ffmpeg,
            "-y", "-hide_banner", "-loglevel", "error",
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
            raise VideoProcessingError(
                f"Thumbnail generation failed: {stderr.decode(errors='ignore')}"
            )
