"""Structured JSON logging with automatic token/secret redaction (Phase 6)."""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict

_JWT_RE = re.compile(r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+")
_BEARER_RE = re.compile(r"(Bearer\s+)[^\s\"']+", re.IGNORECASE)
_KV_SECRET_RE = re.compile(
    r"((?:access_token|refresh_token|client_secret|api_key|secret_key|password|authorization)"
    r"[\"']?\s*[:=]\s*[\"']?)([^\"'\s,}]+)",
    re.IGNORECASE,
)


def redact_sensitive(text: str) -> str:
    """Scrub tokens, JWTs, passwords, and API keys from log strings."""
    if not text:
        return text
    cleaned = _BEARER_RE.sub(r"\1[REDACTED]", text)
    cleaned = _JWT_RE.sub("[REDACTED_JWT]", cleaned)
    cleaned = _KV_SECRET_RE.sub(r"\1[REDACTED]", cleaned)
    return cleaned


class SensitiveDataFilter(logging.Filter):
    """Logging filter that guarantees tokens never appear in log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            rendered = record.getMessage()
        except Exception:  # noqa: BLE001
            rendered = str(record.msg)
        record.msg = redact_sensitive(rendered)
        record.args = None
        return True


class StructuredJsonFormatter(logging.Formatter):
    """Formats log records as single-line JSON with safe redaction."""

    def format(self, record: logging.LogRecord) -> str:
        payload: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_sensitive(record.getMessage()),
        }
        for field in ("request_id", "method", "path", "status_code", "duration_ms"):
            val = getattr(record, field, None)
            if val is not None:
                payload[field] = redact_sensitive(val) if isinstance(val, str) else val
        if record.exc_info:
            payload["exception"] = redact_sensitive(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> logging.Logger:
    """Configure root + application structured logger."""
    root = logging.getLogger()
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    handler = logging.StreamHandler()
    handler.setFormatter(StructuredJsonFormatter())
    handler.addFilter(SensitiveDataFilter())

    preserved_handlers = [
        h for h in root.handlers if type(h).__module__.startswith("_pytest.")
    ]
    root.handlers.clear()
    root.handlers.extend(preserved_handlers)
    root.addHandler(handler)
    return logging.getLogger("tobi_shorts_studio")
