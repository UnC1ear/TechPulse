# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Protocol, Sequence, TypeVar

from src.utils import atomic_write_text

logger = logging.getLogger(__name__)


class _HasId(Protocol):
    id: str


T = TypeVar("T", bound=_HasId)


class SeenStore:
    """Persistent deduplication store backed by state/seen.json."""

    def __init__(self, path: Path, retention_days: int = 90) -> None:
        self.path = path
        self.retention_days = retention_days
        self._seen: dict[str, str] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self._seen = {}
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            seen = data.get("seen", {})
            if isinstance(seen, dict):
                self._seen = {str(k): str(v) for k, v in seen.items()}
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("去重状态文件读取失败（%s: %s），将按空状态初始化", self.path, exc)
            self._seen = {}

    @property
    def is_empty(self) -> bool:
        return not self._seen

    def is_seen(self, item_id: str) -> bool:
        return item_id in self._seen

    def filter_unseen(self, items: Sequence[T]) -> list[T]:
        deduped: list[T] = []
        batch_ids: set[str] = set()
        for item in items:
            if item.id in self._seen or item.id in batch_ids:
                continue
            batch_ids.add(item.id)
            deduped.append(item)
        return deduped

    def mark_seen(self, item_ids: list[str], now: datetime | None = None) -> None:
        ts = (now or datetime.now(timezone.utc)).isoformat()
        for item_id in item_ids:
            if item_id:
                self._seen[item_id] = ts

    def prune(self, now: datetime | None = None) -> int:
        cutoff = (now or datetime.now(timezone.utc)) - timedelta(days=self.retention_days)
        kept: dict[str, str] = {}
        removed = 0
        for item_id, ts_str in self._seen.items():
            try:
                ts = datetime.fromisoformat(ts_str)
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
                if ts >= cutoff:
                    kept[item_id] = ts_str
                else:
                    removed += 1
            except ValueError:
                removed += 1
        self._seen = kept
        return removed

    def save(self) -> None:
        self.prune()
        payload = {"seen": dict(sorted(self._seen.items()))}
        atomic_write_text(
            self.path,
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        )
