"""Smart highlight scoring for transcript segments (Phase 2).

Scores transcript segments using an LLM so the video processor can cut smart
clips at sentence boundaries with strong hooks and emotional peaks.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.services.llm_client import LLMClient, LLMError


class Highlighter:
    def __init__(self, client: Optional[LLMClient] = None) -> None:
        self.client = client or LLMClient()

    def score_segments(
        self, segments: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """Return segments augmented with ``score`` (0-100) and ``reason``."""
        try:
            return self.client.score_segments(segments)
        except LLMError:
            # Graceful fallback: score by length/completeness heuristically.
            scored = []
            for seg in segments:
                text = seg.get("text", "").strip()
                score = 50
                if text.endswith((".", "!", "?")):
                    score += 15  # complete thought
                if len(text) < 120:
                    score += 10  # punchier
                scored.append({**seg, "score": min(score, 100), "reason": "heuristic"})
            return scored

    def select_smart_clips(
        self,
        segments: List[Dict[str, Any]],
        duration: float,
        target_duration: int,
        max_clips: int,
    ) -> List[Dict[str, Any]]:
        """Choose the best non-overlapping segments for smart clips.

        Segments must be sentence-aligned (start/end at punctuation). Returns
        clip windows {start, end, score, reason} sorted by start time.
        """
        scored = self.score_segments(segments)
        scored.sort(key=lambda s: s.get("score", 0), reverse=True)

        chosen: List[Dict[str, Any]] = []
        used_ranges: List[tuple] = []
        for seg in scored:
            if len(chosen) >= max_clips:
                break
            start = float(seg["start"])
            end = float(seg["end"])
            # Expand toward target duration while staying sentence-aligned-ish.
            expanded_end = min(end + (target_duration - (end - start)) / 2, duration)
            expanded_start = max(start - (target_duration - (end - start)) / 2, 0.0)
            # Avoid overlap with already chosen clips.
            if any(
                not (expanded_end <= r[0] or expanded_start >= r[1])
                for r in used_ranges
            ):
                continue
            chosen.append(
                {
                    "start": round(expanded_start, 2),
                    "end": round(expanded_end, 2),
                    "score": seg.get("score", 50),
                    "reason": seg.get("reason", ""),
                }
            )
            used_ranges.append((expanded_start, expanded_end))
        chosen.sort(key=lambda c: c["start"])
        return chosen
