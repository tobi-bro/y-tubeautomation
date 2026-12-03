"""Configurable LLM client for metadata generation and highlight scoring.

Supports OpenAI-compatible chat/completions endpoints and Anthropic.
The provider is selected via ``LLM_PROVIDER`` (openai | anthropic | generic).
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

import requests

from app.core.config import settings


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(
        self,
        provider: Optional[str] = None,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        model: Optional[str] = None,
    ) -> None:
        self.provider = (provider or settings.llm_provider or "openai").lower()
        self.api_key = api_key or settings.llm_api_key or os.getenv("LLM_API_KEY", "")
        self.api_base = api_base or settings.llm_api_base
        self.model = model or settings.llm_model
        self.temperature = settings.llm_temperature
        self.max_tokens = settings.llm_max_tokens

    def _headers(self) -> Dict[str, str]:
        if self.provider == "anthropic":
            return {
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
        return {
            "authorization": f"Bearer {self.api_key}",
            "content-type": "application/json",
        }

    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        response_format: Optional[Dict[str, str]] = None,
    ) -> str:
        if not self.api_key:
            raise LLMError(
                "LLM_API_KEY is not configured. Set it in .env or environment."
            )
        if self.provider == "anthropic":
            return self._chat_anthropic(
                messages, temperature or self.temperature, max_tokens or self.max_tokens
            )
        return self._chat_openai_compatible(
            messages,
            temperature or self.temperature,
            max_tokens or self.max_tokens,
            response_format,
        )

    def _chat_openai_compatible(
        self,
        messages: List[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        response_format: Optional[Dict[str, str]],
    ) -> str:
        url = self.api_base.rstrip("/") + "/chat/completions"
        payload: Dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            payload["response_format"] = response_format
        try:
            resp = requests.post(url, headers=self._headers(), json=payload, timeout=120)
        except requests.RequestException as exc:  # noqa: BLE001
            raise LLMError(f"LLM request failed: {exc}") from exc
        if resp.status_code >= 400:
            raise LLMError(f"LLM API error (HTTP {resp.status_code}): {resp.text[:500]}")
        data = resp.json()
        try:
            return data["choices"][0]["message"]["content"]
        except (KeyError, IndexError) as exc:
            raise LLMError(f"Unexpected LLM response: {data}") from exc

    def _chat_anthropic(self, messages: List[Dict[str, str]], temperature: float, max_tokens: int) -> str:
        url = "https://api.anthropic.com/v1/messages"
        # Anthropic requires a system message separate from user turns.
        system = ""
        user_messages = []
        for m in messages:
            if m.get("role") == "system":
                system = m.get("content", "")
            else:
                user_messages.append(m)
        payload: Dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": user_messages,
        }
        if system:
            payload["system"] = system
        try:
            resp = requests.post(url, headers=self._headers(), json=payload, timeout=120)
        except requests.RequestException as exc:  # noqa: BLE001
            raise LLMError(f"LLM request failed: {exc}") from exc
        if resp.status_code >= 400:
            raise LLMError(f"LLM API error (HTTP {resp.status_code}): {resp.text[:500]}")
        data = resp.json()
        try:
            return data["content"][0]["text"]
        except (KeyError, IndexError) as exc:
            raise LLMError(f"Unexpected LLM response: {data}") from exc

    def score_segments(self, segments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Ask the LLM to score transcript segments for Shorts suitability.

        Each input segment: {start, end, text}. Returns the same list with an
        added ``score`` (0-100) and ``reason`` field.
        """
        if not segments:
            return []
        prompt = (
            "You are a YouTube Shorts editor. Score each transcript segment for "
            "suitability as a viral Short (60-90s vertical video).\n"
            "Criteria: hook strength (first 3 seconds), emotional peak, complete "
            "thought (segment starts/ends at sentence boundaries), and standalone "
            "value without context.\n"
            "Return a JSON array where each item has: start, end, score (0-100 integer), "
            "and reason (one sentence). Do not include any other text.\n\n"
            "Segments:\n"
        )
        for seg in segments:
            prompt += f"- [{seg['start']:.1f}s - {seg['end']:.1f}s] {seg['text']}\n"
        prompt += "\nJSON array:"
        content = self.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.2,
            max_tokens=1024,
            response_format={"type": "json_object"},
        )
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            # Fall back: extract JSON array from text
            start = content.find("[")
            end = content.rfind("]") + 1
            if start == -1 or end == 0:
                raise LLMError(f"LLM did not return valid JSON: {content[:200]}")
            parsed = json.loads(content[start:end])
        scored: List[Dict[str, Any]] = []
        score_map = {s.get("start"): s for s in parsed if isinstance(s, dict)}
        for seg in segments:
            key = round(seg["start"], 1)
            match = score_map.get(key) or next(
                (s for s in parsed if isinstance(s, dict) and abs(s.get("start", -1) - key) < 0.01),
                None,
            )
            scored.append(
                {
                    **seg,
                    "score": int(match.get("score", 50)) if match else 50,
                    "reason": match.get("reason", "") if match else "",
                }
            )
        return scored

    def generate_metadata(
        self,
        source_title: str,
        clip_text: str,
        part_number: int,
        total_parts: int,
    ) -> Dict[str, Any]:
        """Generate title, description, and tags for a clip."""
        prompt = (
            "You are a YouTube Shorts metadata generator. Given a source video title "
            "and a clip transcript, produce metadata optimized for Shorts.\n"
            "Return a JSON object with keys: titles (3 options, each <100 chars, hook-driven), "
            "description (1-2 sentences with relevant hashtags including #shorts), "
            "tags (10-15 tags).\n"
            f'Source title: "{source_title}"\n'
            f"Clip part {part_number} of {total_parts}\n"
            f'Clip transcript: "{clip_text}"\n'
            "JSON:"
        )
        content = self.chat(
            [{"role": "user", "content": prompt}],
            temperature=0.5,
            max_tokens=700,
            response_format={"type": "json_object"},
        )
        try:
            return json.loads(content)
        except json.JSONDecodeError:
            start = content.find("{")
            end = content.rfind("}") + 1
            if start == -1 or end == 0:
                raise LLMError(f"LLM did not return valid JSON: {content[:200]}")
            return json.loads(content[start:end])
