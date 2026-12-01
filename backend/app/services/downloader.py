"""Source-video downloaders.

Supports local uploads (already on disk) and YouTube URLs via yt-dlp.

Important: Downloading YouTube content is only permitted for videos the user
owns or is authorized to process. TOBI SHORTS STUDIO does not verify ownership
on behalf of YouTube — the user accepts responsibility for authorization.
"""

from __future__ import annotations

import os
import re
from typing import Optional
from dataclasses import dataclass

YOUTUBE_URL_RE = re.compile(
    r"(?:https?:\/\/)?(?:www\.|m\.)?(?:youtube\.com\/(?:watch\?(?:.*&)?v=|shorts\/|v\/|embed\/)|youtu\.be\/)([a-zA-Z0-9_-]{11})",
    re.IGNORECASE,
)


def is_youtube_url(url: str) -> bool:
    return bool(YOUTUBE_URL_RE.search(url.strip()))


class DownloadError(RuntimeError):
    pass


@dataclass
class DownloadResult:
    file_path: str
    title: str
    duration_seconds: Optional[int]


def download_youtube_video(url: str, output_dir: str) -> DownloadResult:
    """Download a YouTube video to ``output_dir`` and return download metadata.

    Requires yt-dlp and ffmpeg/ffprobe (for post-processing / merging).
    Raises :class:`DownloadError` on failure.
    """
    import yt_dlp

    os.makedirs(output_dir, exist_ok=True)

    ydl_opts = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "outtmpl": os.path.join(output_dir, "%(id)s.%(ext)s"),
        "merge_output_format": "mp4",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "writethumbnail": False,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if not info:
                raise DownloadError("yt-dlp returned no video information.")
            video_id = info.get("id")
            title = info.get("title") or video_id or "YouTube Video"
            duration = int(info.get("duration") or 0)
            ext = info.get("ext", "mp4")
            file_path = os.path.join(output_dir, f"{video_id}.{ext}")
            if not os.path.exists(file_path):
                # yt-dlp may have renamed or merged; locate by id prefix
                candidates = [f for f in os.listdir(output_dir) if f.startswith(f"{video_id}.")]
                if candidates:
                    file_path = os.path.join(output_dir, candidates[0])
                else:
                    raise DownloadError(f"Downloaded file not found for video id {video_id}.")
            return DownloadResult(
                file_path=file_path,
                title=title,
                duration_seconds=duration if duration > 0 else None,
            )
    except DownloadError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DownloadError(f"Failed to download YouTube video: {exc}") from exc
