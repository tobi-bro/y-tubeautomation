"""AI metadata generation for Shorts (Phase 3).

Uses a configurable LLM provider (openai | anthropic | generic) to generate,
per clip:
- 3 hook-driven title options (each under 100 characters)
- A description with relevant hashtags (#shorts included)
- 10-15 tags
- A suggested thumbnail frame timestamp

Prompts are configurable via environment variables. Falls back to deterministic
rule-based generation when no LLM API key is configured so the app works
offline.
"""

from __future__ import annotations

import json
import random
import re
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.services.llm_client import LLMClient, LLMError


class MetadataGenerator:
    """Generates YouTube Shorts metadata using an LLM with configurable prompts."""

    def __init__(
        self,
        default_hashtags: str = "",
        client: Optional[LLMClient] = None,
    ) -> None:
        self.default_hashtags = default_hashtags
        self.client = client or LLMClient()

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def generate_metadata(
        self,
        source_title: str,
        clip_text: str,
        part_number: int,
        total_parts: int,
        start_time: int = 0,
        end_time: int = 0,
        duration_seconds: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Generate all metadata fields for a clip.

        Returns a dict with keys: titles, description, hashtags, tags,
        thumbnail_frame_seconds.
        """
        base_title = source_title.strip() or "Video"
        try:
            titles = self._generate_titles_llm(
                base_title, clip_text, part_number, total_parts
            )
        except (LLMError, Exception):
            titles = self._generate_titles_fallback(
                base_title, part_number, total_parts
            )

        try:
            desc_result = self._generate_description_llm(
                base_title, clip_text, part_number, total_parts, start_time, end_time
            )
            description = desc_result.get("description", "")
            hashtags_list = desc_result.get("hashtags", [])
        except (LLMError, Exception):
            description = self._generate_description_fallback(
                base_title, part_number, total_parts, start_time, end_time
            )
            hashtags_list = [t.strip() for t in self.default_hashtags.split(",") if t.strip()]
            hashtags_list.append("#shorts")

        try:
            tags = self._generate_tags_llm(base_title, clip_text)
        except (LLMError, Exception):
            tags = self._generate_tags_fallback(clip_text, base_title)

        # Ensure #shorts is present in hashtags
        if "#shorts" not in [t.lower() for t in hashtags_list]:
            hashtags_list.append("#shorts")
        hashtags_str = " ".join(self._dedupe(hashtags_list))

        # Thumbnail frame suggestion
        try:
            frame_seconds = self._suggest_thumbnail_frame_llm(
                clip_text, duration_seconds or 0
            )
        except (LLMError, Exception):
            frame_seconds = self._suggest_thumbnail_frame_fallback(
                duration_seconds or 0
            )

        return {
            "titles": titles[:3],
            "description": description,
            "hashtags": hashtags_str,
            "tags": tags[:15],
            "thumbnail_frame_seconds": frame_seconds,
        }

    # ------------------------------------------------------------------ #
    # Titles (3 options, <100 chars, hook-driven)
    # ------------------------------------------------------------------ #
    def _generate_titles_llm(
        self, source_title: str, clip_text: str, part_number: int, total_parts: int
    ) -> List[str]:
        prompt = (
            f"{settings.metadata_title_prompt}\n\n"
            f'Source title: "{source_title}"\n'
            f"Clip part {part_number} of {total_parts}\n"
            f'Clip transcript excerpt: "{clip_text[:500]}"\n'
            "JSON array of 3 strings:"
        )
        content = self.client.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=300,
            response_format={"type": "json_object"},
        )
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            start = content.find("[")
            end = content.rfind("]") + 1
            if start == -1 or end <= 0:
                raise LLMError("LLM did not return a JSON array for titles")
            data = json.loads(content[start:end])
        if isinstance(data, dict):
            # Some models wrap the array under a key
            for key in ("titles", "title_options", "options"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
            else:
                raise LLMError("LLM returned a JSON object without a titles array")
        titles = [str(t).strip() for t in data if str(t).strip()]
        # Enforce <100 chars
        titles = [t[:100] for t in titles]
        # Ensure we have exactly 3
        while len(titles) < 3:
            titles.append(f"{source_title} — Part {part_number} of {total_parts} (#Shorts)")
        return titles[:3]

    def _generate_titles_fallback(
        self, source_title: str, part_number: int, total_parts: int
    ) -> List[str]:
        hooks = [
            f"You won't believe {source_title} — Part {part_number}",
            f"{source_title}: Part {part_number} of {total_parts} (#Shorts)",
            f"The most shocking moment from {source_title} (Part {part_number})",
        ]
        return [h[:100] for h in hooks[:3]]

    # ------------------------------------------------------------------ #
    # Description + hashtags
    # ------------------------------------------------------------------ #
    def _generate_description_llm(
        self,
        source_title: str,
        clip_text: str,
        part_number: int,
        total_parts: int,
        start_time: int,
        end_time: int,
    ) -> Dict[str, Any]:
        prompt = (
            f"{settings.metadata_description_prompt}\n\n"
            f'Source title: "{source_title}"\n'
            f"Clip part {part_number} of {total_parts}\n"
            f"Segment: {start_time}s – {end_time}s\n"
            f'Clip transcript: "{clip_text[:800]}"\n'
            "JSON object with keys: description (string), hashtags (array of strings):"
        )
        content = self.client.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.5,
            max_tokens=400,
            response_format={"type": "json_object"},
        )
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            start = content.find("{")
            end = content.rfind("}") + 1
            if start == -1 or end <= 0:
                raise LLMError("LLM did not return a JSON object for description")
            return json.loads(content[start:end])

    def _generate_description_fallback(
        self,
        source_title: str,
        part_number: int,
        total_parts: int,
        start_time: int,
        end_time: int,
    ) -> str:
        minutes_start, seconds_start = divmod(int(start_time), 60)
        minutes_end, seconds_end = divmod(int(end_time), 60)
        default_tags = " ".join(
            [t.strip() for t in self.default_hashtags.split(",") if t.strip()]
        )
        return (
            f"{source_title} — Part {part_number} of {total_parts}\n"
            f"\n"
            f"Clip {part_number} of {total_parts} from the full video \"{source_title}\".\n"
            f"Segment: {minutes_start:02d}:{seconds_start:02d} – {minutes_end:02d}:{seconds_end:02d}\n"
            f"\n"
            f"{default_tags} #shorts\n"
            f"Generated automatically with TOBI SHORTS STUDIO."
        )

    # ------------------------------------------------------------------ #
    # Tags (10-15)
    # ------------------------------------------------------------------ #
    def _generate_tags_llm(self, source_title: str, clip_text: str) -> List[str]:
        prompt = (
            f"{settings.metadata_tags_prompt}\n\n"
            f'Source title: "{source_title}"\n'
            f'Clip transcript: "{clip_text[:800]}"\n'
            "JSON array of tag strings:"
        )
        content = self.client.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.5,
            max_tokens=300,
            response_format={"type": "json_object"},
        )
        try:
            data = json.loads(content)
        except json.JSONDecodeError:
            start = content.find("[")
            end = content.rfind("]") + 1
            if start == -1 or end <= 0:
                raise LLMError("LLM did not return a JSON array for tags")
            data = json.loads(content[start:end])
        tags = [str(t).strip() for t in data if str(t).strip()]
        return tags

    def _generate_tags_fallback(self, clip_text: str, source_title: str) -> List[str]:
        # Extract candidate keywords from the transcript
        words = re.findall(r"\b[A-Za-z]{4,}\b", (source_title + " " + clip_text).lower())
        stop = {
            "that", "this", "with", "from", "have", "been", "were", "what",
            "when", "where", "which", "their", "there", "them", "then", "than",
            "your", "youre", "dont", "wont", "cant", "dont", "just", "like",
            "love", "really", "very", "also", "more", "most", "some", "any",
            "think", "know", "going", "going", "make", "made", "take", "taken",
        }
        freq: Dict[str, int] = {}
        for w in words:
            if w not in stop:
                freq[w] = freq.get(w, 0) + 1
        ranked = sorted(freq.items(), key=lambda x: x[1], reverse=True)
        tags = [w for w, _ in ranked[:12]]
        # Pad with generic Shorts tags
        pads = ["#shorts", "#youtubeshorts", "#viral", "#trending", "#fyp"]
        for p in pads:
            if p not in tags and len(tags) < 15:
                tags.append(p)
        return tags[:15]

    # ------------------------------------------------------------------ #
    # Thumbnail frame suggestion
    # ------------------------------------------------------------------ #
    def _suggest_thumbnail_frame_llm(
        self, clip_text: str, duration_seconds: int
    ) -> int:
        prompt = (
            f"{settings.thumbnail_frame_prompt}\n\n"
            f'Clip transcript: "{clip_text[:600]}"\n'
            f"Clip duration: {duration_seconds}s\n"
            "JSON object with key: frame_seconds (number):"
        )
        content = self.client.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.4,
            max_tokens=150,
            response_format={"type": "json_object"},
        )
        try:
            data = json.loads(content)
            return int(data.get("frame_seconds", duration_seconds // 2))
        except (json.JSONDecodeError, ValueError, TypeError):
            start = content.find("{")
            end = content.rfind("}") + 1
            if start == -1 or end <= 0:
                raise LLMError("LLM did not return frame_seconds JSON")
            data = json.loads(content[start:end])
            return int(data.get("frame_seconds", duration_seconds // 2))

    def _suggest_thumbnail_frame_fallback(self, duration_seconds: int) -> int:
        # Suggest a frame near an early hook (first 3-8s), or middle if short
        if duration_seconds <= 0:
            return 0
        if duration_seconds <= 15:
            return max(1, duration_seconds // 2)
        return random.randint(3, min(8, duration_seconds - 1))

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @staticmethod
    def _dedupe(items: List[str]) -> List[str]:
        seen = set()
        out = []
        for item in items:
            key = item.lower().strip()
            if key and key not in seen:
                seen.add(key)
                out.append(item)
        return out
