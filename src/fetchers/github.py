# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import quote

import httpx
from bs4 import BeautifulSoup

from src.config import RuntimeConfig
from src.models import RawItem, SourceStatus
from src.utils import parse_iso_datetime

logger = logging.getLogger(__name__)

USER_AGENT = "TechWeeklyDigestBot/1.0 (+https://github.com)"


def _parse_int(text: str) -> int:
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else 0


def _api_headers(token: str) -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": USER_AGENT,
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def parse_trending_html(html: str, language: str, max_items: int) -> list[RawItem]:
    """Parse github.com/trending?since=weekly HTML into RawItems."""
    soup = BeautifulSoup(html, "html.parser")
    items: list[RawItem] = []

    for article in soup.select("article.Box-row")[:max_items]:
        h2_link = article.select_one("h2 a")
        if not h2_link:
            continue
        href = (h2_link.get("href") or "").strip()
        full_name = href.strip("/")
        if "/" not in full_name:
            continue

        desc_el = article.select_one("p")
        description = desc_el.get_text(" ", strip=True) if desc_el else ""

        lang_el = article.select_one('[itemprop="programmingLanguage"]')
        repo_lang = lang_el.get_text(strip=True) if lang_el else (language or "Unknown")

        star_links = article.select('a[href$="/stargazers"]')
        total_stars = _parse_int(star_links[0].get_text()) if star_links else 0

        weekly_el = article.select_one("span.d-inline-block.float-sm-right")
        weekly_stars = _parse_int(weekly_el.get_text()) if weekly_el else 0

        owner = full_name.split("/")[0]
        url = f"https://github.com/{full_name}"
        tags = ["GitHub Trending"]
        if repo_lang and repo_lang != "Unknown":
            tags.append(repo_lang)

        items.append(
            RawItem(
                id=f"github:repo:{full_name.lower()}",
                platform="github",
                title=full_name,
                url=url,
                author=owner,
                published_at=datetime.now(timezone.utc),
                summary=description,
                metrics={
                    "stars": total_stars,
                    "stars_this_week": weekly_stars,
                    "language": repo_lang,
                },
                tags=tags,
                score_hint=float(weekly_stars * 3 + total_stars * 0.05),
            )
        )
    return items


def _fetch_readme_snippet(
    client: httpx.Client,
    full_name: str,
    headers: dict[str, str],
    max_chars: int,
) -> str:
    readme_headers = {**headers, "Accept": "application/vnd.github.raw+json"}
    try:
        resp = client.get(
            f"https://api.github.com/repos/{full_name}/readme",
            headers=readme_headers,
            timeout=12.0,
        )
        if resp.status_code != 200:
            return ""
        text = resp.text.strip()
        # Strip HTML tags / badge images noise lightly
        text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
        text = re.sub(r"<img[^>]*>", "", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
        return text[:max_chars].strip()
    except Exception as exc:
        logger.debug("GitHub README 抓取失败 (%s): %s", full_name, exc)
        return ""


def _fetch_trending_repos(
    client: httpx.Client,
    gh_cfg: dict[str, Any],
    items_by_id: dict[str, RawItem],
    errors: list[str],
) -> int:
    trending_langs = gh_cfg.get("trending_languages", [""])
    max_trending = int(gh_cfg.get("max_trending_per_lang", 8))
    trending_count = 0
    for lang in trending_langs:
        url = (
            f"https://github.com/trending/{quote(str(lang), safe='')}?since=weekly"
            if lang
            else "https://github.com/trending?since=weekly"
        )
        try:
            resp = client.get(url, headers={"User-Agent": USER_AGENT})
            resp.raise_for_status()
            for item in parse_trending_html(resp.text, lang, max_trending):
                if item.id not in items_by_id:
                    items_by_id[item.id] = item
                    trending_count += 1
                else:
                    existing = items_by_id[item.id]
                    existing.score_hint = max(existing.score_hint, item.score_hint)
        except Exception as exc:
            msg = f"Trending ({lang or 'all'}) 抓取失败: {exc}"
            logger.warning(msg)
            errors.append(msg)
    return trending_count


def _fetch_search_repos(
    client: httpx.Client,
    gh_cfg: dict[str, Any],
    headers: dict[str, str],
    now: datetime,
    cutoff_date: str,
    items_by_id: dict[str, RawItem],
    errors: list[str],
) -> int:
    search_queries = gh_cfg.get("search_queries", [])
    min_stars = int(gh_cfg.get("min_search_stars", 50))
    max_per_query = int(gh_cfg.get("max_search_per_query", 8))
    search_count = 0
    for raw_q in search_queries:
        q = f"{raw_q} created:>={cutoff_date} stars:>={min_stars}"
        try:
            resp = client.get(
                "https://api.github.com/search/repositories",
                params={"q": q, "sort": "stars", "order": "desc", "per_page": max_per_query},
                headers=headers,
            )
            if resp.status_code in (403, 429):
                errors.append("GitHub Search API 触发速率限制（建议配置 GITHUB_TOKEN）")
                break
            resp.raise_for_status()
            data = resp.json()
            for repo in data.get("items", []):
                full_name = repo.get("full_name", "")
                if not full_name:
                    continue
                item_id = f"github:repo:{full_name.lower()}"
                stars = int(repo.get("stargazers_count", 0))
                pub_dt = parse_iso_datetime(repo.get("created_at")) or now
                topics = repo.get("topics") or []
                lang = repo.get("language") or "Unknown"
                if item_id not in items_by_id:
                    items_by_id[item_id] = RawItem(
                        id=item_id,
                        platform="github",
                        title=full_name,
                        url=repo.get("html_url", f"https://github.com/{full_name}"),
                        author=repo.get("owner", {}).get("login", full_name.split("/")[0]),
                        published_at=pub_dt,
                        summary=repo.get("description") or "",
                        metrics={"stars": stars, "language": lang},
                        tags=["New Repo", lang, *topics[:3]],
                        score_hint=float(stars * 2),
                    )
                    search_count += 1
                else:
                    items_by_id[item_id].score_hint += float(stars)
        except Exception as exc:
            msg = f"Search API ({raw_q[:30]}...) 失败: {exc}"
            logger.warning(msg)
            errors.append(msg)
    return search_count


def _fetch_watched_releases(
    client: httpx.Client,
    watched_repos: list[str],
    headers: dict[str, str],
    cutoff: datetime,
    items_by_id: dict[str, RawItem],
    errors: list[str],
) -> int:
    release_count = 0
    for full_name in watched_repos:
        try:
            resp = client.get(
                f"https://api.github.com/repos/{full_name}/releases",
                params={"per_page": 3},
                headers=headers,
            )
            if resp.status_code == 404:
                continue
            if resp.status_code in (403, 429):
                errors.append("GitHub Releases API 触发速率限制")
                break
            resp.raise_for_status()
            for rel in resp.json():
                if rel.get("draft") or rel.get("prerelease"):
                    continue
                pub_dt = parse_iso_datetime(rel.get("published_at") or rel.get("created_at"))
                if not pub_dt or pub_dt < cutoff:
                    continue
                tag_name = rel.get("tag_name") or rel.get("name") or "release"
                rel_id = f"github:release:{full_name.lower()}@{tag_name}"
                body = (rel.get("body") or "").strip()
                items_by_id[rel_id] = RawItem(
                    id=rel_id,
                    platform="github",
                    title=f"{full_name} 发布 {tag_name}",
                    url=rel.get("html_url", f"https://github.com/{full_name}/releases"),
                    author=full_name.split("/")[0],
                    published_at=pub_dt,
                    summary=body[:1200],
                    metrics={"release_tag": tag_name},
                    tags=["Release", full_name],
                    score_hint=800.0,
                )
                release_count += 1
                break
        except Exception as exc:
            msg = f"Release 追踪 ({full_name}) 失败: {exc}"
            logger.warning(msg)
            errors.append(msg)
    return release_count


def _enrich_repo_readmes(
    client: httpx.Client,
    gh_cfg: dict[str, Any],
    headers: dict[str, str],
    items_by_id: dict[str, RawItem],
) -> None:
    max_readme = int(gh_cfg.get("max_readme_fetch", 15))
    readme_max_chars = int(gh_cfg.get("readme_max_chars", 1200))
    repo_items = [it for it in items_by_id.values() if it.id.startswith("github:repo:")]
    repo_items.sort(key=lambda x: x.score_hint, reverse=True)
    for item in repo_items[:max_readme]:
        snippet = _fetch_readme_snippet(client, item.title, headers, readme_max_chars)
        if snippet:
            item.extra_context = snippet


def fetch_github(cfg: RuntimeConfig, lookback_days: int = 7) -> tuple[list[RawItem], SourceStatus]:
    gh_cfg: dict[str, Any] = cfg.github
    if not gh_cfg.get("enabled", True):
        return [], SourceStatus(platform="github", status="disabled")

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=lookback_days)
    cutoff_date = cutoff.strftime("%Y-%m-%d")

    headers = _api_headers(cfg.github_token)
    errors: list[str] = []
    notes: list[str] = []
    items_by_id: dict[str, RawItem] = {}

    with httpx.Client(follow_redirects=True, timeout=20.0) as client:
        trending_count = _fetch_trending_repos(client, gh_cfg, items_by_id, errors)
        notes.append(f"Trending 周榜获取 {trending_count} 个项目")

        search_count = _fetch_search_repos(client, gh_cfg, headers, now, cutoff_date, items_by_id, errors)
        notes.append(f"近 {lookback_days} 天高热新项目获取 {search_count} 个")

        watched_repos = gh_cfg.get("watched_repos", [])
        release_count = _fetch_watched_releases(client, watched_repos, headers, cutoff, items_by_id, errors)
        if watched_repos:
            notes.append(f"重点仓库新 Release 获取 {release_count} 条")

        _enrich_repo_readmes(client, gh_cfg, headers, items_by_id)

    items = sorted(items_by_id.values(), key=lambda x: x.score_hint, reverse=True)
    if not items and errors:
        status_val = "failed"
    elif errors:
        status_val = "degraded"
    else:
        status_val = "ok"

    return items, SourceStatus(
        platform="github",
        status=status_val,
        fetched_count=len(items),
        notes=notes,
        errors=errors[:5],
    )
