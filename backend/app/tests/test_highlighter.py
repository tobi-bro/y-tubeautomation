"""Phase 2: Smart highlighter unit tests (mocked LLM)."""

from __future__ import annotations

from app.services.highlighter import Highlighter
from app.services.llm_client import LLMClient


class FakeLLMClient(LLMClient):
    def __init__(self, scored):
        # Avoid real client init (needs API key).
        object.__setattr__(self, "client", None)
        self._scored = scored

    def score_segments(self, segments):
        return self._scored


def test_highlighter_selects_top_nonoverlapping():
    segments = [
        {"start": 0.0, "end": 5.0, "text": "Hello world this is a great hook."},
        {"start": 5.0, "end": 10.0, "text": "Boring filler content here."},
        {"start": 10.0, "end": 15.0, "text": "Amazing emotional peak moment!"},
    ]
    scored = [
        {**segments[0], "score": 90, "reason": "strong hook"},
        {**segments[1], "score": 20, "reason": "boring"},
        {**segments[2], "score": 85, "reason": "emotional peak"},
    ]
    highlighter = Highlighter(client=FakeLLMClient(scored))
    clips = highlighter.select_smart_clips(segments, duration=60.0, target_duration=10, max_clips=2)
    assert len(clips) == 2
    # Picked the two highest scoring non-overlapping segments.
    scores = [c["score"] for c in clips]
    assert 90 in scores
    assert 85 in scores
    # Sorted by start time.
    assert clips[0]["start"] <= clips[1]["start"]


def test_highlighter_falls_back_heuristically():
    highlighter = Highlighter(client=None)  # no LLM client configured
    segments = [
        {"start": 0.0, "end": 5.0, "text": "Wow this is incredible!"},
        {"start": 50.0, "end": 55.0, "text": "um uh like you know"},
    ]
    clips = highlighter.select_smart_clips(segments, duration=60.0, target_duration=10, max_clips=5)
    assert len(clips) == 2
    # The complete-thought segment should score higher.
    assert clips[0]["score"] >= clips[1]["score"]
