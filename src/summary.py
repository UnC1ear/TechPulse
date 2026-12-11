# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import os
from pathlib import Path

MAX_SUMMARY_BYTES = 900_000
TRUNCATION_NOTICE = (
    "\n\n> *(Truncated to fit GitHub Actions Job Summary limit; "
    "download the workflow artifact for the complete report.)*\n"
)


def write_github_step_summary(markdown_body: str, *, heading: str = "") -> bool:
    """Append rendered Markdown to GITHUB_STEP_SUMMARY when running inside GitHub Actions."""
    summary_path = os.getenv("GITHUB_STEP_SUMMARY", "").strip()
    if not summary_path:
        return False

    content = ""
    if heading:
        content += f"{heading.strip()}\n\n"
    content += markdown_body.rstrip() + "\n\n"

    encoded = content.encode("utf-8")
    if len(encoded) > MAX_SUMMARY_BYTES:
        notice_bytes = TRUNCATION_NOTICE.encode("utf-8")
        budget = max(1024, MAX_SUMMARY_BYTES - len(notice_bytes))
        truncated = encoded[:budget].decode("utf-8", errors="ignore").rstrip()
        content = truncated + TRUNCATION_NOTICE

    target = Path(summary_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as f:
        f.write(content)
    return True
