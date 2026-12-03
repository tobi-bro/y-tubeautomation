"""Phase 3: AI metadata generation tests."""

from __future__ import annotations

from app.services.metadata_generator import MetadataGenerator


class FakeLLMClient:
    """Deterministic fake LLM for testing without an API key."""

    def chat(self, messages, temperature=None, max_tokens=None, response_format=None):
        user_msg = messages[-1]["content"] if messages else ""
        if "title" in user_msg.lower() and "3" in user_msg:
            return '["Shocking Moment #1", "You WONT Believe This", "The Truth About Video"]'
        if "description" in user_msg.lower() and "hashtag" in user_msg.lower():
            return '{"description": "An amazing clip from the full video.", "hashtags": ["#shorts", "#viral", "#gaming"]}'
        if "tag" in user_msg.lower():
            return '["gaming", "shorts", "viral", "youtube", "trending", "fyp", "clip", "video", "fun", "epic", "wow", "omg"]'
        if "frame" in user_msg.lower() or "thumbnail" in user_msg.lower():
            return '{"frame_seconds": 5}'
        return "{}"


def test_generate_metadata_llm_path():
    client = FakeLLMClient()
    gen = MetadataGenerator(default_hashtags="#shorts #gaming", client=client)
    result = gen.generate_metadata(
        source_title="My Awesome Video",
        clip_text="this is a great clip with amazing moments",
        part_number=1,
        total_parts=3,
        start_time=0,
        end_time=30,
        duration_seconds=30,
    )
    assert len(result["titles"]) == 3
    assert all(len(t) <= 100 for t in result["titles"])
    assert "#shorts" in result["hashtags"].lower()
    assert result["description"]
    assert len(result["tags"]) >= 10
    assert result["thumbnail_frame_seconds"] == 5


def test_generate_metadata_fallback_no_llm():
    gen = MetadataGenerator(default_hashtags="#shorts #gaming")  # no client -> no API key
    result = gen.generate_metadata(
        source_title="My Awesome Video",
        clip_text="this is a great clip",
        part_number=2,
        total_parts=5,
        start_time=60,
        end_time=90,
        duration_seconds=30,
    )
    assert len(result["titles"]) == 3
    assert all(len(t) <= 100 for t in result["titles"])
    assert "#shorts" in result["hashtags"].lower()
    assert result["description"]
    assert "01:00 – 01:30" in result["description"]
    assert 0 <= result["thumbnail_frame_seconds"] <= 30


def test_titles_under_100_chars():
    client = FakeLLMClient()
    gen = MetadataGenerator(client=client)
    # Fake returns titles under 100; verify enforcement with a long title
    result = gen.generate_metadata(
        source_title="A" * 200,
        clip_text="x",
        part_number=1,
        total_parts=1,
        start_time=0,
        end_time=10,
        duration_seconds=10,
    )
    assert all(len(t) <= 100 for t in result["titles"])
