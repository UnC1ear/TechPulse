# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import logging
import re
import threading
from contextlib import nullcontext
from datetime import datetime
from typing import Any

import feedparser
import httpx

from src.config import RuntimeConfig
from src.fetchers.common import clean_html_text, extract_lab_meta, parse_feed_entry_time
from src.models import AINewsItem, LabRegion, MonitorSourceStatus
from src.utils import parse_iso_datetime

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml, application/xml, text/xml;q=0.9, */*;q=0.8",
}

TWEET_ID_RE = re.compile(r"/status(?:es)?/(\d+)")


def extract_tweet_id(url: str) -> str:
    match = TWEET_ID_RE.search(url or "")
    return match.group(1) if match else ""


def canonical_x_url(handle: str, tweet_id: str) -> str:
    return f"https://x.com/{handle}/status/{tweet_id}"


def make_x_item_id(handle: str, tweet_id: str) -> str:
    return f"ai_x:{handle.lower()}:{tweet_id}"


def _make_tweet_headline(handle: str, text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if len(cleaned) > 95:
        cleaned = cleaned[:92].rstrip() + "..."
    return f"@{handle}: {cleaned}" if cleaned else f"@{handle} 发布新动态"


def parse_x_rss(
    xml_text: str,
    handle: str,
    lab_id: str,
    lab_name: str,
    lab_color: str,
    cutoff: datetime | None,
    max_items: int = 6,
    include_replies: bool = False,
    include_retweets: bool = False,
    region: LabRegion = "global",
    parsed_feed: Any | None = None,
) -> list[AINewsItem]:
    """Parse X/Twitter RSS output from Nitter/xcancel or RSSHub."""
    feed = parsed_feed if parsed_feed is not None else feedparser.parse(xml_text)
    items: list[AINewsItem] = []
    seen_ids: set[str] = set()

    for entry in feed.entries:
        raw_title = clean_html_text(entry.get("title") or "")
        raw_desc = clean_html_text(entry.get("summary") or entry.get("description") or "")
        link = str(entry.get("link") or entry.get("id") or "").strip()

        # Filter replies & retweets based on Nitter / RSSHub conventions
        is_reply = raw_title.startswith("R to @") or raw_title.startswith("Re ")
        is_retweet = raw_title.startswith("RT by @") or raw_title.startswith("RT @")
        if is_reply and not include_replies:
            continue
        if is_retweet and not include_retweets:
            continue

        tweet_id = extract_tweet_id(link)
        if not tweet_id:
            continue

        published_at = parse_feed_entry_time(entry)
        if cutoff and published_at and published_at < cutoff:
            continue

        item_id = make_x_item_id(handle, tweet_id)
        if item_id in seen_ids:
            continue
        seen_ids.add(item_id)

        body = raw_desc if len(raw_desc) >= len(raw_title) else raw_title
        items.append(
            AINewsItem(
                id=item_id,
                lab_id=lab_id,
                lab_name=lab_name,
                lab_color=lab_color,
                channel="x",
                source_name=f"@{handle}",
                title=_make_tweet_headline(handle, body),
                url=canonical_x_url(handle, tweet_id),
                published_at=published_at,
                content=body,
                author=f"@{handle}",
                region=region,
            )
        )
        if len(items) >= max_items:
            break

    return items


def fetch_x_via_api(
    client: httpx.Client,
    bearer_token: str,
    handle: str,
    lab_id: str,
    lab_name: str,
    lab_color: str,
    cutoff: datetime | None,
    max_items: int = 6,
    include_replies: bool = False,
    include_retweets: bool = False,
    region: LabRegion = "global",
) -> list[AINewsItem]:
    """Fetch recent tweets via official X API v2 using Bearer Token."""
    headers = {
        "Authorization": f"Bearer {bearer_token}",
        "User-Agent": "AI-News-Monitor/1.0",
    }
    user_resp = client.get(
        f"https://api.x.com/2/users/by/username/{handle}",
        headers=headers,
        timeout=15,
    )
    user_resp.raise_for_status()
    user_data = user_resp.json().get("data") or {}
    user_id = user_data.get("id")
    if not user_id:
        raise ValueError(f"X API 未找到用户 @{handle}")

    excludes: list[str] = []
    if not include_replies:
        excludes.append("replies")
    if not include_retweets:
        excludes.append("retweets")

    params: dict[str, Any] = {
        "max_results": max(5, min(max_items, 20)),
        "tweet.fields": "created_at,entities",
    }
    if excludes:
        params["exclude"] = ",".join(excludes)

    tweets_resp = client.get(
        f"https://api.x.com/2/users/{user_id}/tweets",
        headers=headers,
        params=params,
        timeout=15,
    )
    tweets_resp.raise_for_status()
    raw_tweets = tweets_resp.json().get("data") or []

    items: list[AINewsItem] = []
    for tw in raw_tweets:
        tweet_id = str(tw.get("id") or "").strip()
        text = str(tw.get("text") or "").strip()
        if not tweet_id or not text:
            continue

        published_at = parse_iso_datetime(tw.get("created_at"))

        if cutoff and published_at and published_at < cutoff:
            continue

        items.append(
            AINewsItem(
                id=make_x_item_id(handle, tweet_id),
                lab_id=lab_id,
                lab_name=lab_name,
                lab_color=lab_color,
                channel="x",
                source_name=f"@{handle}",
                title=_make_tweet_headline(handle, text),
                url=canonical_x_url(handle, tweet_id),
                published_at=published_at,
                content=text,
                author=f"@{handle}",
                region=region,
            )
        )
        if len(items) >= max_items:
            break

    return items


class _MirrorBreaker:
    """Thread-safe circuit breaker for X RSS mirrors."""

    def __init__(
        self,
        dead_mirrors: dict[str, int] | None,
        lock: threading.Lock | None,
        threshold: int = 3,
    ) -> None:
        self._dead = dead_mirrors
        self._lock = lock if lock is not None else nullcontext()
        self._threshold = threshold

    def is_dead(self, base_url: str) -> bool:
        if self._dead is None:
            return False
        with self._lock:
            return self._dead.get(base_url, 0) >= self._threshold

    def reset(self, base_url: str) -> None:
        if self._dead is None:
            return
        with self._lock:
            self._dead[base_url] = 0

    def record_failure(self, base_url: str, exc: Exception) -> None:
        if self._dead is None:
            return
        should_count = isinstance(
            exc, (httpx.TimeoutException, httpx.ConnectError, httpx.NetworkError, ValueError)
        ) or (
            isinstance(exc, httpx.HTTPStatusError)
            and (exc.response.status_code >= 500 or exc.response.status_code in (401, 403, 429, 451))
        )
        if should_count:
            with self._lock:
                self._dead[base_url] = self._dead.get(base_url, 0) + 1


def _try_rss_source(
    client: httpx.Client,
    cfg: RuntimeConfig,
    breaker: _MirrorBreaker,
    base: str,
    rss_url: str,
    label: str,
    via: str,
    timeout: httpx.Timeout,
    handle: str,
    lab_id: str,
    lab_name: str,
    lab_color: str,
    source_name: str,
    cutoff: datetime | None,
    max_items: int,
    include_replies: bool,
    include_retweets: bool,
    region: LabRegion,
    errors: list[str],
) -> tuple[list[AINewsItem], MonitorSourceStatus] | None:
    if breaker.is_dead(base):
        return None
    try:
        resp = client.get(rss_url, headers=DEFAULT_HEADERS, timeout=timeout, follow_redirects=True)
        resp.raise_for_status()
        if len(resp.content) > 5 * 1024 * 1024:
            raise ValueError("RSS 响应超过 5 MiB")
        feed_check = feedparser.parse(resp.text)
        if not feed_check.entries and getattr(feed_check, "bozo", False):
            raise ValueError("非有效 RSS 响应")
        breaker.reset(base)
        items = parse_x_rss(
            xml_text=resp.text,
            handle=handle,
            lab_id=lab_id,
            lab_name=lab_name,
            lab_color=lab_color,
            cutoff=cutoff,
            max_items=max_items,
            include_replies=include_replies,
            include_retweets=include_retweets,
            region=region,
            parsed_feed=feed_check,
        )
        return (
            items,
            MonitorSourceStatus(
                lab_name=lab_name,
                channel="x",
                source_name=source_name,
                status="degraded" if cfg.x_bearer_token else "ok",
                fetched_count=len(items),
                via=via,
            ),
        )
    except Exception as exc:
        breaker.record_failure(base, exc)
        safe_err = cfg.redact_secret(str(exc))
        errors.append(f"{label}({base}): {safe_err}")
        logger.debug("%s 抓取 @%s 失败 (%s): %s", label, handle, base, safe_err)
        return None


def fetch_x_account(
    client: httpx.Client,
    cfg: RuntimeConfig,
    lab: dict[str, Any],
    handle: str,
    cutoff: datetime | None,
    dead_mirrors: dict[str, int] | None = None,
    dead_mirrors_lock: threading.Lock | None = None,
) -> tuple[list[AINewsItem], MonitorSourceStatus]:
    """Fetch recent posts for an X account: X API v2 -> self-hosted RSSHub -> Nitter RSS -> public RSSHub."""
    x_cfg = cfg.ai_monitor.get("x", {})
    lab_id, lab_name, lab_color, region = extract_lab_meta(lab)
    source_name = f"@{handle}"

    if not x_cfg.get("enabled", True):
        return (
            [],
            MonitorSourceStatus(lab_name=lab_name, channel="x", source_name=source_name, status="disabled"),
        )

    max_items = int(x_cfg.get("max_tweets_per_account", 6))
    include_replies = bool(x_cfg.get("include_replies", False))
    include_retweets = bool(x_cfg.get("include_retweets", False))
    errors: list[str] = []
    mirror_timeout = httpx.Timeout(connect=4.0, read=6.0, write=4.0, pool=4.0)
    self_rsshub_timeout = httpx.Timeout(connect=5.0, read=12.0, write=5.0, pool=5.0)
    breaker = _MirrorBreaker(dead_mirrors, dead_mirrors_lock)

    if cfg.x_bearer_token:
        try:
            items = fetch_x_via_api(
                client=client,
                bearer_token=cfg.x_bearer_token,
                handle=handle,
                lab_id=lab_id,
                lab_name=lab_name,
                lab_color=lab_color,
                cutoff=cutoff,
                max_items=max_items,
                include_replies=include_replies,
                include_retweets=include_retweets,
                region=region,
            )
            return (
                items,
                MonitorSourceStatus(
                    lab_name=lab_name,
                    channel="x",
                    source_name=source_name,
                    status="ok",
                    fetched_count=len(items),
                    via="x_api",
                ),
            )
        except Exception as exc:
            errors.append(f"X API: {exc}")
            logger.warning("X API 抓取 @%s 失败，尝试 RSSHub/镜像降级: %s", handle, exc)

    self_base = cfg.rsshub_base_url.strip().rstrip("/")
    candidates: list[tuple[str, str, str, str, httpx.Timeout]] = []
    if self_base:
        candidates.append((
            self_base,
            cfg.build_rsshub_url(self_base, f"/twitter/user/{handle}"),
            "自建RSSHub",
            "rsshub_self",
            self_rsshub_timeout,
        ))
    for instance in x_cfg.get("nitter_instances", []):
        base = str(instance).rstrip("/")
        if base:
            candidates.append((base, f"{base}/{handle}/rss", "Nitter", "nitter", mirror_timeout))
    for mirror in x_cfg.get("rsshub_mirrors", []):
        base = str(mirror).rstrip("/")
        if base and not (self_base and base == self_base):
            candidates.append((base, f"{base}/twitter/user/{handle}", "RSSHub", "rsshub", mirror_timeout))

    for base, rss_url, label, via, timeout in candidates:
        res = _try_rss_source(
            client=client,
            cfg=cfg,
            breaker=breaker,
            base=base,
            rss_url=rss_url,
            label=label,
            via=via,
            timeout=timeout,
            handle=handle,
            lab_id=lab_id,
            lab_name=lab_name,
            lab_color=lab_color,
            source_name=source_name,
            cutoff=cutoff,
            max_items=max_items,
            include_replies=include_replies,
            include_retweets=include_retweets,
            region=region,
            errors=errors,
        )
        if res is not None:
            return res

    detail = f"（{' | '.join(errors[-2:])}）" if errors else "（建议配置自建 RSSHUB_BASE_URL 或 X_BEARER_TOKEN）"
    return (
        [],
        MonitorSourceStatus(
            lab_name=lab_name,
            channel="x",
            source_name=source_name,
            status="failed",
            fetched_count=0,
            error=f"所有 X 抓取源均失败{detail}",
        ),
    )
