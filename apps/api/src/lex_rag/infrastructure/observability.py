"""Structured Single-Line NDJSON Logger with W3C Trace Correlation & PII Redaction."""

from __future__ import annotations

import contextvars
import json
import os
import re
import sys
from datetime import UTC, datetime

trace_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("trace_id", default="")
span_id_ctx: contextvars.ContextVar[str] = contextvars.ContextVar("span_id", default="")

RE_SECRET_PATTERNS = (
    re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE),
    re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"),
    re.compile(r"\bsk-[0-9A-Za-z\-_]{16,}\b"),
    re.compile(r"\b\d{16}\b"),  # Indonesian 16-digit NIK redaction
)


def new_trace_id() -> str:
    return os.urandom(16).hex()


def new_span_id() -> str:
    return os.urandom(8).hex()


def scrub_sensitive(value: object) -> object:
    if isinstance(value, str):
        out = value
        for pat in RE_SECRET_PATTERNS:
            out = pat.sub("[REDACTED]", out)
        return out
    if isinstance(value, dict):
        redacted: dict[str, object] = {}
        for k, v in value.items():
            if any(secret_key in k.lower() for secret_key in ("api_key", "password", "secret", "token", "authorization")):
                redacted[k] = "[REDACTED]"
            else:
                redacted[k] = scrub_sensitive(v)
        return redacted
    if isinstance(value, (list, tuple)):
        return [scrub_sensitive(x) for x in value]
    return value


def log_event(level: str, event: str, **fields: object) -> None:
    payload: dict[str, object] = {
        "timestamp": datetime.now(UTC).isoformat(),
        "level": level.upper(),
        "event": event,
        "trace_id": trace_id_ctx.get() or new_trace_id(),
        "span_id": span_id_ctx.get() or new_span_id(),
    }
    for k, v in fields.items():
        payload[k] = scrub_sensitive(v)
    sys.stderr.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stderr.flush()

