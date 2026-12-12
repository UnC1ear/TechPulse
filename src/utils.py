# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

SHANGHAI_TZ = timezone(timedelta(hours=8), name="CST")
_HEX_COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def atomic_write_text(path: Path, content: str, encoding: str = "utf-8") -> None:
    """Write text atomically via a unique same-directory temp file and replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.parent / f".{path.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp"
    try:
        tmp.write_text(content, encoding=encoding)
        tmp.replace(path)
    except Exception:
        tmp.unlink(missing_ok=True)
        raise


def safe_http_url(url: str | None) -> str:
    """Return url if it uses an http/https scheme with a host, else empty string."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    if parts.scheme.lower() not in ("http", "https") or not parts.netloc:
        return ""
    return raw


def safe_hex_color(color: str | None, default: str = "#2563eb") -> str:
    """Validate a 6-digit CSS hex color."""
    raw = str(color or "").strip()
    return raw if _HEX_COLOR_RE.match(raw) else default


def sanitize_header_value(value: str | None) -> str:
    """Strip CR/LF characters from email header values to prevent header injection."""
    return re.sub(r"[\r\n]+", " ", str(value or "")).strip()


def safe_int(value: Any, default: int = 0) -> int:
    """Convert numeric values safely, returning default for None or malformed strings."""
    if value is None or isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value)
    text = str(value).strip()
    if not text:
        return default
    try:
        return int(text)
    except ValueError:
        try:
            return int(float(text))
        except ValueError:
            return default


def parse_iso_datetime(value: str | None) -> datetime | None:
    """Parse an ISO-8601 datetime string into a UTC-aware datetime."""
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except ValueError:
        return None
