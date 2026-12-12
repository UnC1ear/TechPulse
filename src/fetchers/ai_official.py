# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import feedparser
import httpx
from bs4 import BeautifulSoup

from src.fetchers.common import clean_html_text, extract_lab_meta, parse_feed_entry_time
from src.models import AINewsItem, LabRegion, MonitorSourceStatus

logger = logging.getLogger(__name__)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8",
}

TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "ref",
    "fbclid",
    "gclid",
}

GENERIC_LINK_LABELS = {
    "read more",
    "learn more",
    "read",
    "more",
    "view",
    "news",
    "blog",
    "engineering",
    "research",
}


def canonicalize_url(url: str) -> str:
    """Normalize a URL for stable deduplication across RSS and HTML sources."""
    raw = url.strip()
    if not raw:
        return ""
    parts = urlsplit(raw)
    scheme = parts.scheme.lower() or "https"
    if scheme not in ("http", "https") or not parts.netloc:
        return ""
    query_pairs = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=False)
        if k.lower() not in TRACKING_PARAMS
    ]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((
        scheme,
        parts.netloc.lower(),
        path,
        urlencode(query_pairs),
        "",
    ))


def make_official_item_id(lab_id: str, url: str) -> str:
    return f"ai_web:{lab_id}:{canonicalize_url(url)}"


def parse_official_rss(
    xml_text: str,
    lab_id: str,
    lab_name: str,
    lab_color: str,
    source_name: str,
    cutoff: datetime | None,
    max_items: int = 8,
    region: LabRegion = "global",
    parsed_feed: Any | None = None,
) -> list[AINewsItem]:
    """Parse an RSS/Atom feed from an AI lab's official blog or newsroom."""
    feed = parsed_feed if parsed_feed is not None else feedparser.parse(xml_text)
    items: list[AINewsItem] = []
    seen_ids: set[str] = set()

    for entry in feed.entries:
        link = (entry.get("link") or "").strip()
        title = clean_html_text(entry.get("title") or "")
        if not link or not title:
            continue

        published_at = parse_feed_entry_time(entry)
        if cutoff and published_at and published_at < cutoff:
            continue

        canon_url = canonicalize_url(link)
        if not canon_url:
            continue
        item_id = make_official_item_id(lab_id, canon_url)
        if item_id in seen_ids:
            continue
        seen_ids.add(item_id)

        content_parts: list[str] = []
        if entry.get("content"):
            for c in entry.get("content", []):
                val = c.get("value") if isinstance(c, dict) else getattr(c, "value", "")
                if val:
                    content_parts.append(clean_html_text(val))
        if not content_parts and entry.get("summary"):
            content_parts.append(clean_html_text(entry.get("summary", "")))
        content = "\n".join(p for p in content_parts if p).strip()

        author = clean_html_text(entry.get("author") or source_name)
        items.append(
            AINewsItem(
                id=item_id,
                lab_id=lab_id,
                lab_name=lab_name,
                lab_color=lab_color,
                channel="official_web",
                source_name=source_name,
                title=title,
                url=canon_url,
                published_at=published_at,
                content=content,
                author=author,
                region=region,
            )
        )
        if len(items) >= max_items:
            break

    return items


def parse_official_html(
    html_text: str,
    base_url: str,
    link_prefix: str,
    lab_id: str,
    lab_name: str,
    lab_color: str,
    source_name: str,
    max_items: int = 8,
    region: LabRegion = "global",
) -> list[AINewsItem]:
    """Fallback HTML parser for official newsroom pages without native RSS."""
    soup = BeautifulSoup(html_text, "html.parser")
    items: list[AINewsItem] = []
    seen_ids: set[str] = set()

    norm_prefix = "/" + link_prefix.strip("/") + "/"
    base_host = urlsplit(base_url).netloc.lower()

    for anchor in soup.find_all("a", href=True):
        href = str(anchor["href"]).strip()
        if not href or href.startswith(("#", "mailto:", "javascript:")):
            continue

        abs_url = urljoin(base_url, href)
        parts = urlsplit(abs_url)
        if parts.netloc.lower() != base_host:
            continue
        if not parts.path.startswith(norm_prefix):
            continue
        # Skip links pointing only to the index page itself
        slug = parts.path[len(norm_prefix):].strip("/")
        if not slug:
            continue

        canon_url = canonicalize_url(abs_url)
        item_id = make_official_item_id(lab_id, canon_url)
        if item_id in seen_ids:
            continue

        # Extract title from heading inside anchor or anchor text
        heading = anchor.find(["h1", "h2", "h3", "h4"])
        title = clean_html_text(heading.get_text(" ", strip=True) if heading else anchor.get_text(" ", strip=True))
        if not title or title.lower() in GENERIC_LINK_LABELS or len(title) < 6:
            parent = anchor.parent
            if parent:
                parent_heading = parent.find(["h1", "h2", "h3", "h4"])
                if parent_heading:
                    title = clean_html_text(parent_heading.get_text(" ", strip=True))
        if not title or title.lower() in GENERIC_LINK_LABELS or len(title) < 6:
            continue

        # Grab nearby paragraph snippet if available
        snippet = ""
        para = anchor.find("p")
        if para:
            snippet = clean_html_text(para.get_text(" ", strip=True))
        elif anchor.parent:
            parent_para = anchor.parent.find("p")
            if parent_para:
                snippet = clean_html_text(parent_para.get_text(" ", strip=True))
        if snippet == title:
            snippet = ""

        seen_ids.add(item_id)
        items.append(
            AINewsItem(
                id=item_id,
                lab_id=lab_id,
                lab_name=lab_name,
                lab_color=lab_color,
                channel="official_web",
                source_name=source_name,
                title=title,
                url=canon_url,
                published_at=None,
                content=snippet,
                author=source_name,
                region=region,
            )
        )
        if len(items) >= max_items:
            break

    return items


def enrich_official_article(
    client: httpx.Client,
    item: AINewsItem,
    max_chars: int = 3000,
) -> None:
    """Best-effort fetch of full article body text for a newly discovered official post."""
    if item.channel != "official_web" or not item.url:
        return
    try:
        resp = client.get(item.url, headers=DEFAULT_HEADERS, timeout=15, follow_redirects=True)
        resp.raise_for_status()
        content_type = resp.headers.get("content-type", "").lower()
        if "html" not in content_type and "xml" not in content_type:
            return

        soup = BeautifulSoup(resp.text, "html.parser")
        for tag in soup(["script", "style", "nav", "header", "footer", "aside", "noscript", "svg"]):
            tag.decompose()

        container = soup.find("article") or soup.find("main") or soup.body
        if not container:
            return

        paragraphs: list[str] = []
        total_len = 0
        for el in container.find_all(["h1", "h2", "h3", "p", "li"]):
            if el.name == "li" and el.find("p"):
                continue
            text = re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip()
            if len(text) < 20:
                continue
            paragraphs.append(text)
            total_len += len(text) + 1
            if total_len >= max_chars:
                break

        extracted = "\n".join(paragraphs)[:max_chars].strip()
        if len(extracted) > len(item.content):
            item.content = extracted
    except Exception as exc:
        logger.debug("抓取文章正文失败 (%s): %s", item.url, exc)


def fetch_official_site(
    client: httpx.Client,
    lab: dict[str, Any],
    site: dict[str, Any],
    cutoff: datetime | None,
    max_items: int = 8,
) -> tuple[list[AINewsItem], MonitorSourceStatus]:
    """Fetch news items from one official website using RSS first, then HTML fallback."""
    lab_id, lab_name, lab_color, region = extract_lab_meta(lab)
    source_name = str(site.get("name") or lab_name)
    rss_urls: list[str] = list(site.get("rss_urls") or [])
    html_url = str(site.get("html_url") or site.get("url") or "").strip()
    link_prefix = str(site.get("link_prefix") or "").strip()

    errors: list[str] = []

    # 1. Try RSS / Atom URLs in order
    for rss_url in rss_urls:
        try:
            resp = client.get(rss_url, headers=DEFAULT_HEADERS, timeout=15, follow_redirects=True)
            resp.raise_for_status()
            if len(resp.content) > 5 * 1024 * 1024:
                raise ValueError(f"RSS 响应超过 5 MiB ({rss_url})")
            feed_check = feedparser.parse(resp.text)
            if not feed_check.entries and getattr(feed_check, "bozo", False):
                raise ValueError(f"无效 RSS 内容 ({rss_url})")
            items = parse_official_rss(
                xml_text=resp.text,
                lab_id=lab_id,
                lab_name=lab_name,
                lab_color=lab_color,
                source_name=source_name,
                cutoff=cutoff,
                max_items=max_items,
                region=region,
                parsed_feed=feed_check,
            )
            return (
                items,
                MonitorSourceStatus(
                    lab_name=lab_name,
                    channel="official_web",
                    source_name=source_name,
                    status="ok",
                    fetched_count=len(items),
                    via="rss",
                ),
            )
        except Exception as exc:
            errors.append(f"RSS({rss_url}): {exc}")
            logger.debug("官网 RSS 抓取失败 %s: %s", rss_url, exc)

    # 2. Fallback to HTML scraping if configured
    if html_url and link_prefix:
        try:
            resp = client.get(html_url, headers=DEFAULT_HEADERS, timeout=15, follow_redirects=True)
            resp.raise_for_status()
            items = parse_official_html(
                html_text=resp.text,
                base_url=html_url,
                link_prefix=link_prefix,
                lab_id=lab_id,
                lab_name=lab_name,
                lab_color=lab_color,
                source_name=source_name,
                max_items=max_items,
                region=region,
            )
            status_val = "degraded" if rss_urls else "ok"
            return (
                items,
                MonitorSourceStatus(
                    lab_name=lab_name,
                    channel="official_web",
                    source_name=source_name,
                    status=status_val,
                    fetched_count=len(items),
                    via="html",
                    error="RSS 不可用，已降级 HTML 解析" if rss_urls else "",
                ),
            )
        except Exception as exc:
            errors.append(f"HTML({html_url}): {exc}")
            logger.warning("官网 HTML 抓取失败 %s: %s", html_url, exc)

    return (
        [],
        MonitorSourceStatus(
            lab_name=lab_name,
            channel="official_web",
            source_name=source_name,
            status="failed",
            fetched_count=0,
            error=" | ".join(errors[-2:]) if errors else "未配置有效的 RSS 或 HTML 抓取地址",
        ),
    )
