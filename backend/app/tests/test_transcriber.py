"""Phase 2: Whisper transcriber unit tests (ASS captions, time formatting)."""

from __future__ import annotations

from app.services.transcriber import WordTiming, TranscriptionResult


def test_word_timing_creation():
    w = WordTiming(word="hello", start=0.0, end=0.5, confidence=0.99)
    assert w.word == "hello"
    assert w.start == 0.0
    assert w.end == 0.5
    assert w.confidence == 0.99


def test_transcription_result_assembly():
    words = [WordTiming(word="Shorts", start=0.0, end=0.4), WordTiming(word="rule", start=0.4, end=0.9)]
    result = TranscriptionResult(
        text="Shorts rule",
        language="en",
        words=words,
    )
    assert result.text == "Shorts rule"
    assert result.language == "en"
    assert len(result.words) == 2


def test_ass_time_formatting():
    from app.services.video_processor import VideoProcessor

    assert VideoProcessor._format_ass_time(0.0) == "0:00:00.00"
    assert VideoProcessor._format_ass_time(1.5) == "0:00:01.50"
    assert VideoProcessor._format_ass_time(61.25) == "0:01:01.25"
    assert VideoProcessor._format_ass_time(3661.0) == "1:01:01.00"


def test_ass_color_conversion():
    from app.services.video_processor import VideoProcessor

    assert VideoProcessor._ass_color("white") == "&H00FFFFFF"
    assert VideoProcessor._ass_color("red") == "&H000000FF"
    assert VideoProcessor._ass_color("#FF0000") == "&H000000FF"
    assert VideoProcessor._ass_color("#00FF00") == "&H0000FF00"
    assert VideoProcessor._ass_color("unknown") == "&H00FFFFFF"


def test_ass_subtitle_structure():
    from app.services.video_processor import VideoProcessor

    import tempfile
    import os
    words = [
        WordTiming(word="Hello", start=0.0, end=0.5),
        WordTiming(word="world", start=0.5, end=1.0),
    ]
    fd, path = tempfile.mkstemp(suffix=".ass")
    os.close(fd)
    try:
        VideoProcessor._write_ass_subtitles(path, words)
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
        assert "[Script Info]" in content
        assert "[V4+ Styles]" in content
        assert "[Events]" in content
        assert "0:00:00.00" in content
        assert "0:00:00.50" in content
        assert "Hello" in content
        assert "world" in content
    finally:
        os.remove(path)
