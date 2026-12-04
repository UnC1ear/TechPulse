# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Any

import feedparser
import httpx

from src.config import RuntimeConfig
from src.fetchers.common import parse_feed_entry_time
from src.models import RawItem, SourceStatus

logger = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def _extract_transcript(video_id: str, max_chars: int) -> str:
    """Best-effort YouTube transcript extraction supporting both v0.6 and v1.x APIs."""
    try:
        from youtube_transcript_api import YouTubeTranscriptApi
    except ImportError:
        return ""

    langs = ["zh-Hans", "zh-CN", "zh", "en"]
    try:
        # v1.x instance-based API
        api = YouTubeTranscriptApi()
        if hasattr(api, "fetch"):
            fetched = api.fetch(video_id, languages=langs)
            texts = [getattr(seg, "text", "") for seg in fetched]
        elif hasattr(YouTubeTranscriptApi, "get_transcript"):
            # v0.6 static API
            fetched = YouTubeTranscriptApi.get_transcript(video_id, languages=langs)
            texts = [seg.get("text", "") for seg in fetched]
        else:
            return ""
        joined = " ".join(t.strip() for t in texts if t and t.strip())
        return joined[:max_chars]
    except Exception as exc:
        logger.debug("YouTube 字幕抓取失败 (%s): %s", video_id, exc)
        return ""


def parse_youtube_feed(
    xml_content: str,
    channel_name: str,
    category: str,
    cutoff: datetime,
    max_videos: int,
) -> list[RawItem]:
    """Parse a YouTube channel Atom RSS feed into RawItems."""
    feed = feedparser.parse(xml_content)
    items: list[RawItem] = []

    for entry in feed.entries:
        pub_dt = parse_feed_entry_time(entry) or datetime.now(timezone.utc)

        if pub_dt < cutoff:
            continue

        video_id = entry.get("yt_videoid", "").strip()
        link = entry.get("link", "").strip()
        if not video_id and "v=" in link:
            video_id = link.split("v=")[-1].split("&")[0]
        if not video_id:
            continue

        title = (entry.get("title") or "").strip()
        # Skip YouTube Shorts if explicitly marked or ultra-short placeholder
        if not title:
            continue

        description = (entry.get("summary") or entry.get("media_description") or "").strip()

        views = 0
        media_stats = entry.get("media_statistics")
        if isinstance(media_stats, dict):
            try:
                views = int(media_stats.get("views", 0))
            except (ValueError, TypeError):
                views = 0

        items.append(
            RawItem(
                id=f"youtube:{video_id}",
                platform="youtube",
                title=title,
                url=link or f"https://www.youtube.com/watch?v={video_id}",
                author=channel_name,
                published_at=pub_dt,
                summary=description[:1200],
                metrics={"views": views} if views else {},
                tags=[t for t in [category, "YouTube"] if t],
                score_hint=float(views * 0.01 + 100.0),
            )
        )
        if len(items) >= max_videos:
            break

    return items


def fetch_youtube(cfg: RuntimeConfig, lookback_days: int = 7) -> tuple[list[RawItem], SourceStatus]:
    yt_cfg: dict[str, Any] = cfg.youtube
    if not yt_cfg.get("enabled", True):
        return [], SourceStatus(platform="youtube", status="disabled")

    channels = yt_cfg.get("channels", [])
    if not channels:
        return [], SourceStatus(
            platform="youtube",
            status="degraded",
            notes=["未在 config.yaml 中配置 YouTube 频道"],
        )

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=lookback_days)
    max_per_channel = int(yt_cfg.get("max_videos_per_channel", 5))

    items: list[RawItem] = []
    errors: list[str] = []
    notes: list[str] = []
    ok_channels = 0

    with httpx.Client(
        follow_redirects=True,
        timeout=15.0,
        headers={"User-Agent": USER_AGENT},
    ) as client:
        for ch in channels:
            ch_name = ch.get("name", "Unknown")
            ch_id = (ch.get("channel_id") or "").strip()
            category = ch.get("category", "")
            if not ch_id:
                continue

            rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={ch_id}"
            try:
                resp = client.get(rss_url)
                resp.raise_for_status()
                parsed = parse_youtube_feed(
                    resp.text, ch_name, category, cutoff, max_per_channel
                )
                items.extend(parsed)
                ok_channels += 1
            except Exception as exc:
                msg = f"频道 {ch_name} ({ch_id}) RSS 获取失败: {exc}"
                logger.warning(msg)
                errors.append(msg)

    notes.append(f"成功拉取 {ok_channels}/{len(channels)} 个频道 RSS，近 {lookback_days} 天视频 {len(items)} 条")

    # Best-effort transcript enrichment for top videos
    items.sort(key=lambda x: x.score_hint, reverse=True)
    if yt_cfg.get("fetch_transcripts", True) and items:
        max_transcripts = int(yt_cfg.get("max_transcripts", 8))
        max_chars = int(yt_cfg.get("transcript_max_chars", 2500))
        enriched = 0
        for item in items[:max_transcripts]:
            video_id = item.id.split(":", 1)[-1]
            transcript = _extract_transcript(video_id, max_chars)
            if transcript:
                item.extra_context = transcript
                enriched += 1
        notes.append(f"字幕增强成功 {enriched}/{min(len(items), max_transcripts)} 条（失败已自动降级为标题+简介）")

    if ok_channels == 0 and errors:
        status_val = "failed"
    elif errors:
        status_val = "degraded"
    else:
        status_val = "ok"

    return items, SourceStatus(
        platform="youtube",
        status=status_val,
        fetched_count=len(items),
        notes=notes,
        errors=errors[:5],
    )
