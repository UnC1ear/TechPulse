# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import re
from calendar import timegm
from datetime import datetime, timezone
from typing import Any

from bs4 import BeautifulSoup

from src.models import LabRegion


def clean_html_text(raw: str) -> str:
    """Strip HTML markup if present and collapse whitespace."""
    if not raw:
        return ""
    if "<" in raw and ">" in raw:
        soup = BeautifulSoup(raw, "html.parser")
        text = soup.get_text(" ", strip=True)
    else:
        text = raw
    return re.sub(r"\s+", " ", text).strip()


def parse_feed_entry_time(entry: Any) -> datetime | None:
    """Extract a UTC datetime from a feedparser entry's parsed timestamp fields."""
    for attr in ("published_parsed", "updated_parsed", "created_parsed"):
        parsed = getattr(entry, attr, None)
        if parsed is None and isinstance(entry, dict):
            parsed = entry.get(attr)
        if parsed:
            try:
                return datetime.fromtimestamp(timegm(parsed), tz=timezone.utc)
            except (OverflowError, OSError, ValueError, TypeError):
                continue
    return None


def extract_lab_meta(lab: dict[str, Any]) -> tuple[str, str, str, LabRegion]:
    """Extract normalized (lab_id, lab_name, lab_color, region) from lab config."""
    lab_id = str(lab.get("id", "ai"))
    lab_name = str(lab.get("name", lab_id))
    lab_color = str(lab.get("color", "#1f2937"))
    region: LabRegion = "cn" if str(lab.get("region", "global")).lower() == "cn" else "global"
    return lab_id, lab_name, lab_color, region
