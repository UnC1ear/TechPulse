# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any

import httpx

from src.config import RuntimeConfig
from src.fetchers.common import extract_lab_meta
from src.models import AINewsItem, LabRegion, MonitorSourceStatus
from src.utils import parse_iso_datetime

logger = logging.getLogger(__name__)

DEFAULT_EXCLUDE_HF_PATTERNS: list[str] = [
    r"(?i)(?:^|[-_./])(gguf|awq|gptq|mlx|exl2|int4|int8|fp8|fp4|nf4|bnb|bitsandbytes|quant|4bit|8bit)(?:$|[-_./])",
]


def is_quantized_or_derived_model(
    model_id: str,
    exclude_patterns: list[str] | None = None,
) -> bool:
    """Return True if a HuggingFace model name looks like a quantized/derived variant."""
    patterns = exclude_patterns if exclude_patterns is not None else DEFAULT_EXCLUDE_HF_PATTERNS
    repo_name = model_id.split("/", 1)[-1]
    for pat in patterns:
        if re.search(pat, repo_name):
            return True
    return False


def parse_huggingface_models(
    raw_models: list[dict[str, Any]],
    org: str,
    lab_id: str,
    lab_name: str,
    lab_color: str,
    region: LabRegion,
    cutoff: datetime | None,
    max_items: int = 8,
    exclude_patterns: list[str] | None = None,
) -> list[AINewsItem]:
    """Parse HuggingFace /api/models JSON response into AINewsItems with quantization filtering."""
    items: list[AINewsItem] = []
    seen_ids: set[str] = set()

    for m in raw_models:
        model_id = str(m.get("id") or m.get("modelId") or "").strip()
        if not model_id:
            continue
        if is_quantized_or_derived_model(model_id, exclude_patterns=exclude_patterns):
            continue

        created_at = parse_iso_datetime(m.get("createdAt"))
        if cutoff and (created_at is None or created_at < cutoff):
            continue

        item_id = f"ai_hf:{model_id.lower()}"
        if item_id in seen_ids:
            continue
        seen_ids.add(item_id)

        pipeline_tag = str(m.get("pipeline_tag") or "").strip()
        library_name = str(m.get("library_name") or "").strip()
        raw_tags = [str(t) for t in (m.get("tags") or []) if isinstance(t, str)]
        clean_tags = [
            t for t in raw_tags
            if not t.startswith(("arxiv:", "region:", "license:", "base_model:", "endpoints_"))
        ][:6]

        parts: list[str] = [f"HuggingFace 官方组织 {org} 发布了新模型仓库 {model_id}。"]
        if pipeline_tag:
            parts.append(f"任务类型：{pipeline_tag}")
        if library_name:
            parts.append(f"框架：{library_name}")
        if clean_tags:
            parts.append(f"标签：{', '.join(clean_tags)}")

        items.append(
            AINewsItem(
                id=item_id,
                lab_id=lab_id,
                lab_name=lab_name,
                lab_color=lab_color,
                channel="huggingface",
                source_name=f"HF/{org}",
                title=f"新开源模型：{model_id}",
                url=f"https://huggingface.co/{model_id}",
                published_at=created_at,
                content=" | ".join(parts),
                author=org,
                region=region,
            )
        )
        if len(items) >= max_items:
            break

    return items


def fetch_huggingface_org_models(
    client: httpx.Client,
    cfg: RuntimeConfig,
    lab: dict[str, Any],
    org: str,
    cutoff: datetime | None,
) -> tuple[list[AINewsItem], MonitorSourceStatus]:
    """Fetch newly published models from a HuggingFace organization."""
    hf_cfg = cfg.ai_monitor.get("huggingface", {})
    lab_id, lab_name, lab_color, region = extract_lab_meta(lab)
    source_name = f"HF/{org}"

    if not hf_cfg.get("enabled", True):
        return (
            [],
            MonitorSourceStatus(
                lab_name=lab_name,
                channel="huggingface",
                source_name=source_name,
                status="disabled",
            ),
        )

    max_items = int(hf_cfg.get("max_models_per_org", 6))
    exclude_patterns = hf_cfg.get("exclude_model_patterns", DEFAULT_EXCLUDE_HF_PATTERNS)

    try:
        resp = client.get(
            "https://huggingface.co/api/models",
            params={
                "author": org,
                "sort": "createdAt",
                "direction": "-1",
                "limit": max(20, max_items * 4),
            },
            headers={"User-Agent": "AI-News-Monitor/1.0"},
            timeout=15,
        )
        resp.raise_for_status()
        raw_models = resp.json()
        if not isinstance(raw_models, list):
            raise ValueError("HuggingFace API 返回格式异常")

        items = parse_huggingface_models(
            raw_models=raw_models,
            org=org,
            lab_id=lab_id,
            lab_name=lab_name,
            lab_color=lab_color,
            region=region,
            cutoff=cutoff,
            max_items=max_items,
            exclude_patterns=exclude_patterns,
        )
        return (
            items,
            MonitorSourceStatus(
                lab_name=lab_name,
                channel="huggingface",
                source_name=source_name,
                status="ok",
                fetched_count=len(items),
                via="hf_api",
            ),
        )
    except Exception as exc:
        logger.warning("HuggingFace 抓取 %s 失败: %s", org, exc)
        return (
            [],
            MonitorSourceStatus(
                lab_name=lab_name,
                channel="huggingface",
                source_name=source_name,
                status="failed",
                fetched_count=0,
                error=str(exc),
            ),
        )


def parse_github_org_repos(
    raw_repos: list[dict[str, Any]],
    org: str,
    lab_id: str,
    lab_name: str,
    lab_color: str,
    region: LabRegion,
    cutoff: datetime | None,
    max_items: int = 6,
) -> list[AINewsItem]:
    """Parse newly created non-fork repositories from a GitHub organization."""
    items: list[AINewsItem] = []
    seen_ids: set[str] = set()

    for repo in raw_repos:
        if repo.get("fork") or repo.get("archived") or repo.get("private"):
            continue
        full_name = str(repo.get("full_name") or "").strip()
        html_url = str(repo.get("html_url") or "").strip()
        if not full_name or not html_url:
            continue

        created_at = parse_iso_datetime(repo.get("created_at"))
        if cutoff and (created_at is None or created_at < cutoff):
            continue

        item_id = f"ai_gh_repo:{full_name.lower()}"
        if item_id in seen_ids:
            continue
        seen_ids.add(item_id)

        desc = str(repo.get("description") or "").strip()
        lang = str(repo.get("language") or "").strip()
        stars = int(repo.get("stargazers_count") or 0)
        topics = [str(t) for t in (repo.get("topics") or [])[:5]]

        meta_parts = [p for p in [desc, f"语言：{lang}" if lang else "", f"Stars：{stars}" if stars else "", f"标签：{', '.join(topics)}" if topics else ""] if p]
        items.append(
            AINewsItem(
                id=item_id,
                lab_id=lab_id,
                lab_name=lab_name,
                lab_color=lab_color,
                channel="github",
                source_name=f"GitHub/{org}",
                title=f"新开源仓库：{full_name}",
                url=html_url,
                published_at=created_at,
                content=" | ".join(meta_parts) or f"{org} 发布了新的开源仓库 {full_name}。",
                author=org,
                region=region,
            )
        )
        if len(items) >= max_items:
            break

    return items


def _fetch_org_recent_releases(
    client: httpx.Client,
    headers: dict[str, str],
    org: str,
    lab_id: str,
    lab_name: str,
    lab_color: str,
    region: LabRegion,
    cutoff: datetime | None,
    check_releases_top: int,
) -> list[AINewsItem]:
    if check_releases_top <= 0:
        return []
    try:
        pushed_resp = client.get(
            f"https://api.github.com/orgs/{org}/repos",
            params={"sort": "pushed", "direction": "desc", "per_page": check_releases_top},
            headers=headers,
            timeout=15,
        )
        if pushed_resp.status_code != 200:
            return []
        pushed_repos = pushed_resp.json()
    except Exception as exc:
        logger.warning("GitHub 获取组织 %s 最近更新仓库列表失败: %s", org, exc)
        return []

    if not isinstance(pushed_repos, list):
        return []

    releases: list[AINewsItem] = []
    for repo in pushed_repos:
        if repo.get("fork") or repo.get("archived"):
            continue
        full_name = str(repo.get("full_name") or "").strip()
        if not full_name:
            continue
        try:
            rel_resp = client.get(
                f"https://api.github.com/repos/{full_name}/releases/latest",
                headers=headers,
                timeout=12,
            )
            if rel_resp.status_code != 200:
                continue
            rel = rel_resp.json()
        except Exception as exc:
            logger.warning("GitHub 抓取 %s 最新 Release 失败: %s", full_name, exc)
            continue

        if not isinstance(rel, dict) or rel.get("draft") or rel.get("prerelease"):
            continue
        pub_at = parse_iso_datetime(rel.get("published_at") or rel.get("created_at"))
        if cutoff and (pub_at is None or pub_at < cutoff):
            continue
        tag = str(rel.get("tag_name") or "").strip()
        rel_url = str(rel.get("html_url") or "").strip()
        if not tag or not rel_url:
            continue
        rel_name = str(rel.get("name") or tag).strip()
        rel_body = str(rel.get("body") or "").strip()[:2500]
        releases.append(
            AINewsItem(
                id=f"ai_gh_rel:{full_name.lower()}:{tag.lower()}",
                lab_id=lab_id,
                lab_name=lab_name,
                lab_color=lab_color,
                channel="github",
                source_name=f"GitHub/{org}",
                title=f"{full_name} 发布 {rel_name}",
                url=rel_url,
                published_at=pub_at,
                content=rel_body or f"{full_name} 发布了新版本 {rel_name}。",
                author=org,
                region=region,
            )
        )
    return releases


def fetch_github_org_updates(
    client: httpx.Client,
    cfg: RuntimeConfig,
    lab: dict[str, Any],
    org: str,
    cutoff: datetime | None,
) -> tuple[list[AINewsItem], MonitorSourceStatus]:
    """Fetch newly created repos and recent releases for a GitHub organization."""
    gh_cfg = cfg.ai_monitor.get("github", {})
    lab_id, lab_name, lab_color, region = extract_lab_meta(lab)
    source_name = f"GitHub/{org}"

    if not gh_cfg.get("enabled", True):
        return (
            [],
            MonitorSourceStatus(
                lab_name=lab_name,
                channel="github",
                source_name=source_name,
                status="disabled",
            ),
        )

    max_items = int(gh_cfg.get("max_items_per_org", 6))
    check_releases_top = int(gh_cfg.get("check_releases_top_repos", 3))

    headers: dict[str, str] = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "AI-News-Monitor/1.0",
    }
    if cfg.github_token:
        headers["Authorization"] = f"Bearer {cfg.github_token}"

    try:
        # 1. Newly created repos
        resp = client.get(
            f"https://api.github.com/orgs/{org}/repos",
            params={"sort": "created", "direction": "desc", "per_page": 10},
            headers=headers,
            timeout=15,
        )
        resp.raise_for_status()
        raw_repos = resp.json()
        if not isinstance(raw_repos, list):
            raise ValueError("GitHub API 返回格式异常")

        items = parse_github_org_repos(
            raw_repos=raw_repos,
            org=org,
            lab_id=lab_id,
            lab_name=lab_name,
            lab_color=lab_color,
            region=region,
            cutoff=cutoff,
            max_items=max_items,
        )

        # 2. Recent releases from top recently-pushed repos (fault-isolated per repo)
        items.extend(
            _fetch_org_recent_releases(
                client=client,
                headers=headers,
                org=org,
                lab_id=lab_id,
                lab_name=lab_name,
                lab_color=lab_color,
                region=region,
                cutoff=cutoff,
                check_releases_top=check_releases_top,
            )
        )

        return (
            items[:max_items],
            MonitorSourceStatus(
                lab_name=lab_name,
                channel="github",
                source_name=source_name,
                status="ok",
                fetched_count=len(items[:max_items]),
                via="github_api",
            ),
        )
    except Exception as exc:
        logger.warning("GitHub 抓取组织 %s 失败: %s", org, exc)
        return (
            [],
            MonitorSourceStatus(
                lab_name=lab_name,
                channel="github",
                source_name=source_name,
                status="failed",
                fetched_count=0,
                error=str(exc),
            ),
        )
