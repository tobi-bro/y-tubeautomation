"""Whisper transcription via faster-whisper with word-level timestamps.

Transcribes a source video's audio and stores word-level timestamps so captions
can be burned in per-word and smart clip boundaries can align to sentence ends.
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass, field
from typing import List, Optional

from app.core.config import settings


class TranscriptionError(RuntimeError):
    pass


@dataclass
class WordTiming:
    word: str
    start: float
    end: float
    confidence: Optional[float] = None


@dataclass
class TranscriptSegment:
    text: str
    start: float
    end: float
    words: List[WordTiming] = field(default_factory=list)


@dataclass
class TranscriptionResult:
    text: str
    language: str
    segments: List[TranscriptSegment] = field(default_factory=list)
    words: List[WordTiming] = field(default_factory=list)


class Transcriber:
    def __init__(
        self,
        model: Optional[str] = None,
        compute_type: Optional[str] = None,
        language: Optional[str] = None,
    ) -> None:
        self.model = model or settings.whisper_model
        self.compute_type = compute_type or settings.whisper_compute_type
        self.language = language or settings.whisper_language or None
        self._model = None

    def _load_model(self):
        if self._model is None:
            try:
                from faster_whisper import WhisperModel
            except ImportError as exc:  # pragma: no cover
                raise TranscriptionError(
                    "faster-whisper is not installed. Run: pip install faster-whisper"
                ) from exc
            self._model = WhisperModel(
                self.model,
                compute_type=self.compute_type,
                cpu_threads=max(1, (os.cpu_count() or 2) // 2),
            )
        return self._model

    def extract_audio(self, video_path: str, output_audio: str) -> None:
        """Extract mono 16kHz WAV from a video via FFmpeg (best for Whisper)."""
        cmd = [
            settings.ffmpeg_path,
            "-y",
            "-hide_banner",
            "-loglevel", "error",
            "-i", video_path,
            "-vn",
            "-acodec", "pcm_s16le",
            "-ar", "16000",
            "-ac", "1",
            output_audio,
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise TranscriptionError(
                f"FFmpeg audio extraction failed: {proc.stderr[:1000]}"
            )
        if not os.path.exists(output_audio) or os.path.getsize(output_audio) == 0:
            raise TranscriptionError("Audio extraction produced an empty file.")

    def transcribe(self, video_path: str) -> TranscriptionResult:
        """Transcribe a video file and return word-level timestamps."""
        model = self._load_model()
        # Extract audio to a temp WAV next to the video.
        base = os.path.splitext(video_path)[0]
        audio_path = base + "_whisper.wav"
        try:
            self.extract_audio(video_path, audio_path)
            segments_iter, info = model.transcribe(
                audio_path,
                language=self.language,
                word_timestamps=True,
                vad_filter=True,
            )
            segments: List[TranscriptSegment] = []
            words: List[WordTiming] = []
            text_parts: List[str] = []
            for seg in segments_iter:
                seg_words = [
                    WordTiming(
                        word=w.word,
                        start=float(w.start),
                        end=float(w.end),
                        confidence=float(w.probability) if w.probability is not None else None,
                    )
                    for w in (seg.words or [])
                ]
                segments.append(
                    TranscriptSegment(
                        text=seg.text,
                        start=float(seg.start),
                        end=float(seg.end),
                        words=seg_words,
                    )
                )
                for w in seg_words:
                    words.append(w)
                text_parts.append(seg.text)
            return TranscriptionResult(
                text=" ".join(text_parts).strip(),
                language=getattr(info, "language", "unknown") or "unknown",
                segments=segments,
                words=words,
            )
        finally:
            if os.path.exists(audio_path):
                try:
                    os.remove(audio_path)
                except OSError:
                    pass
