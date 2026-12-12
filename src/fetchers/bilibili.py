# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import hashlib
import logging
import re
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from typing import Any

import feedparser
import httpx

from src.config import RuntimeConfig
from src.fetchers.common import parse_feed_entry_time
from src.models import RawItem, SourceStatus
from src.utils import safe_int

logger = logging.getLogger(__name__)

# Official Bilibili WBI mixin key index table
MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52,
]

BILI_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Referer": "https://www.bilibili.com/",
    "Origin": "https://www.bilibili.com",
}


def get_mixin_key(orig: str) -> str:
    return "".join(orig[i] for i in MIXIN_KEY_ENC_TAB if i < len(orig))[:32]


def sign_wbi_params(params: dict[str, Any], img_key: str, sub_key: str) -> dict[str, str]:
    """Sign query parameters using Bilibili's WBI algorithm."""
    mixin_key = get_mixin_key(img_key + sub_key)
    curr_time = round(time.time())
    signed: dict[str, str] = {k: str(v) for k, v in params.items()}
    signed["wts"] = str(curr_time)
    signed = dict(sorted(signed.items()))
    # Strip characters disallowed by Bilibili WBI spec
    cleaned = {
        k: "".join(ch for ch in v if ch not in "!'()*")
        for k, v in signed.items()
    }
    query = urllib.parse.urlencode(cleaned)
    w_rid = hashlib.md5((query + mixin_key).encode("utf-8")).hexdigest()
    cleaned["w_rid"] = w_rid
    return cleaned


def _warm_up_anonymous_cookies(client: httpx.Client) -> None:
    """Fetch anonymous buvid3/buvid4 cookies via Bilibili SPI endpoint to reduce -352 risk-control hits."""
    try:
        resp = client.get("https://api.bilibili.com/x/frontend/finger/spi", timeout=10.0)
        if resp.status_code == 200:
            data = (resp.json() or {}).get("data") or {}
            b_3 = data.get("b_3", "")
            b_4 = data.get("b_4", "")
            if b_3:
                client.cookies.set("buvid3", b_3, domain=".bilibili.com")
            if b_4:
                client.cookies.set("buvid4", b_4, domain=".bilibili.com")
    except Exception as exc:
        logger.debug("B 站匿名 buvid 预热失败: %s", exc)


def _fetch_wbi_keys(client: httpx.Client) -> tuple[str, str] | None:
    try:
        resp = client.get("https://api.bilibili.com/x/web-interface/nav", timeout=12.0)
        resp.raise_for_status()
        data = resp.json().get("data", {})
        wbi_img = data.get("wbi_img", {})
        img_url = wbi_img.get("img_url", "")
        sub_url = wbi_img.get("sub_url", "")
        if not img_url or not sub_url:
            return None
        img_key = img_url.rsplit("/", 1)[-1].split(".")[0]
        sub_key = sub_url.rsplit("/", 1)[-1].split(".")[0]
        return img_key, sub_key
    except Exception as exc:
        logger.warning("获取 B 站 WBI 密钥失败: %s", exc)
        return None


def _strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", " ", text or "").strip()


def _extract_bvid(url: str) -> str:
    m = re.search(r"(BV[0-9A-Za-z]+)", url or "")
    return m.group(1) if m else ""


def _fetch_rsshub_fallback(
    client: httpx.Client,
    mirrors: list[str],
    route: str,
    author_fallback: str,
    category: str,
    cutoff: datetime,
    max_items: int,
    cfg: RuntimeConfig | None = None,
) -> tuple[list[RawItem], str | None, str | None]:
    """Try configured RSSHub mirrors in order as fallback when direct Bilibili API is rate-limited.
    Returns: (items, mirror_used, last_error)
    """
    last_err = None
    for mirror in mirrors:
        url = cfg.build_rsshub_url(mirror, route) if cfg else f"{mirror.rstrip('/')}{route}"
        try:
            resp = client.get(url, timeout=15.0)
            resp.raise_for_status()
            feed = feedparser.parse(resp.text)
            if not feed.entries:
                last_err = f"{mirror} 返回空 Feed"
                continue

            items: list[RawItem] = []
            for entry in feed.entries:
                pub_dt = parse_feed_entry_time(entry) or datetime.now(timezone.utc)
                if pub_dt < cutoff:
                    continue

                link = (entry.get("link") or "").strip()
                bvid = _extract_bvid(link)
                item_id = f"bilibili:{bvid}" if bvid else f"bilibili:url:{hashlib.md5(link.encode()).hexdigest()[:12]}"
                title = (entry.get("title") or "").strip()
                if not title:
                    continue

                summary = _strip_html(entry.get("summary") or "")[:1000]
                author = (entry.get("author") or author_fallback).strip()
                items.append(
                    RawItem(
                        id=item_id,
                        platform="bilibili",
                        title=title,
                        url=link,
                        author=author,
                        published_at=pub_dt,
                        summary=summary,
                        tags=[t for t in [category, "Bilibili", "RSSHub"] if t],
                        score_hint=120.0,
                    )
                )
                if len(items) >= max_items:
                    break
            return items, mirror, None
        except Exception as exc:
            err_msg = cfg.redact_secret(str(exc)) if cfg else str(exc)
            last_err = f"{mirror}: {err_msg}"
    return [], None, last_err


def _fetch_ai_conclusion(
    client: httpx.Client,
    bvid: str,
    cid: int,
    up_mid: int,
    wbi_keys: tuple[str, str],
) -> str:
    """Best-effort Bilibili official AI summary extraction (requires valid Cookie)."""
    if not (bvid and cid and up_mid):
        return ""
    try:
        params = sign_wbi_params(
            {"bvid": bvid, "cid": cid, "up_mid": up_mid},
            wbi_keys[0],
            wbi_keys[1],
        )
        resp = client.get(
            "https://api.bilibili.com/x/web-interface/view/conclusion/get",
            params=params,
            timeout=10.0,
        )
        if resp.status_code != 200:
            return ""
        payload = resp.json()
        if payload.get("code") != 0:
            return ""
        model_result = (payload.get("data") or {}).get("model_result") or {}
        summary = (model_result.get("summary") or "").strip()
        outline = model_result.get("outline") or []
        parts = [summary] if summary else []
        for sec in outline[:6]:
            sec_title = sec.get("title", "")
            if sec_title:
                parts.append(f"- {sec_title}")
        return "\n".join(parts)[:1800]
    except Exception as exc:
        logger.debug("B站 AI 总结抓取失败 (%s): %s", bvid, exc)
        return ""


def _parse_bili_video_item(
    v: dict[str, Any],
    now: datetime,
    cutoff: datetime,
    default_author: str,
    tag_label: str = "B站科技热门",
) -> RawItem | None:
    """Parse a Bilibili ranking/dynamic/popular video dict into a RawItem."""
    pubdate = safe_int(v.get("pubdate"))
    pub_dt = datetime.fromtimestamp(pubdate, tz=timezone.utc) if pubdate > 0 else now
    if pub_dt < cutoff:
        return None
    bvid = str(v.get("bvid") or "").strip()
    if not bvid:
        return None
    stat = v.get("stat") or {}
    views = safe_int(stat.get("view"))
    likes = safe_int(stat.get("like"))
    owner = v.get("owner") or {}
    tname = str(v.get("tname") or "").strip()
    return RawItem(
        id=f"bilibili:{bvid}",
        platform="bilibili",
        title=str(v.get("title") or "").strip(),
        url=f"https://www.bilibili.com/video/{bvid}",
        author=str(owner.get("name") or default_author),
        published_at=pub_dt,
        summary=str(v.get("desc") or "").strip()[:1000],
        metrics={
            "views": views,
            "likes": likes,
            "cid": safe_int(v.get("cid")),
            "mid": safe_int(owner.get("mid")),
        },
        tags=[t for t in [tname, tag_label] if t],
        score_hint=float(views * 0.003 + likes * 0.05),
    )


def _fetch_single_up_direct(
    client: httpx.Client,
    uid: Any,
    up_name: str,
    category: str,
    wbi_keys: tuple[str, str],
    cutoff: datetime,
    max_per_up: int,
    items_by_id: dict[str, RawItem],
) -> tuple[bool, int]:
    try:
        params = sign_wbi_params(
            {
                "mid": uid,
                "ps": 10,
                "pn": 1,
                "order": "pubdate",
                "dm_img_list": "[]",
                "dm_img_str": "V2ViR0wgMS4wIChPcGVuR0wgRVMgMi4wIENocm9taXVtKQ",
                "dm_cover_img_str": "QU5HTEUgKE5WSURJQSkgR2VGb3JjZSwgRGlyZWN0M0QxMSB2c181XzAgcHNfNV8w",
                "dm_img_inter": '{"ds":[],"wh":[0,0,0],"of":[0,0,0]}',
            },
            wbi_keys[0],
            wbi_keys[1],
        )
        resp = client.get(
            "https://api.bilibili.com/x/space/wbi/arc/search",
            params=params,
            headers={"Referer": f"https://space.bilibili.com/{uid}/video"},
        )
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("code") != 0:
            logger.warning("UP主 %s 直连返回 code=%s: %s", up_name, payload.get("code"), payload.get("message"))
            return False, 0
        vlist = ((payload.get("data") or {}).get("list") or {}).get("vlist") or []
        added = 0
        for v in vlist:
            created_ts = safe_int(v.get("created"))
            if created_ts <= 0:
                continue
            pub_dt = datetime.fromtimestamp(created_ts, tz=timezone.utc)
            if pub_dt < cutoff:
                continue
            bvid = str(v.get("bvid") or "").strip()
            if not bvid:
                continue
            play = safe_int(v.get("play"))
            item_id = f"bilibili:{bvid}"
            items_by_id[item_id] = RawItem(
                id=item_id,
                platform="bilibili",
                title=str(v.get("title") or "").strip(),
                url=f"https://www.bilibili.com/video/{bvid}",
                author=up_name,
                published_at=pub_dt,
                summary=str(v.get("description") or "").strip()[:1000],
                metrics={"views": play, "aid": safe_int(v.get("aid")), "mid": safe_int(uid)},
                tags=[t for t in [category, "Bilibili UP主"] if t],
                score_hint=float(play * 0.005 + 180.0),
            )
            added += 1
            if added >= max_per_up:
                break
        return True, added
    except Exception as exc:
        logger.warning("UP主 %s 直连异常: %s", up_name, exc)
        return False, 0


def _fetch_up_videos(
    client: httpx.Client,
    cfg: RuntimeConfig,
    bili_cfg: dict[str, Any],
    wbi_keys: tuple[str, str] | None,
    mirrors: list[str],
    cutoff: datetime,
    items_by_id: dict[str, RawItem],
    errors: list[str],
    rsshub_client: httpx.Client | None = None,
) -> tuple[int, bool]:
    ups = bili_cfg.get("ups", [])
    max_per_up = int(bili_cfg.get("max_videos_per_up", 5))
    up_fetched = 0
    used_fallback = False

    for idx, up in enumerate(ups):
        up_name = up.get("name", "Unknown")
        uid = up.get("uid")
        category = up.get("category", "")
        if not uid:
            continue
        if idx > 0:
            time.sleep(1.5)

        direct_ok = False
        if wbi_keys:
            direct_ok, added = _fetch_single_up_direct(
                client, uid, up_name, category, wbi_keys, cutoff, max_per_up, items_by_id
            )
            up_fetched += added

        if not direct_ok:
            used_fallback = True
            fb_items, mirror_used, fb_err = _fetch_rsshub_fallback(
                rsshub_client or client,
                mirrors,
                f"/bilibili/user/video/{uid}",
                up_name,
                category,
                cutoff,
                max_per_up,
                cfg=cfg,
            )
            if mirror_used:
                for it in fb_items:
                    if it.id not in items_by_id:
                        items_by_id[it.id] = it
                        up_fetched += 1
            else:
                errors.append(f"UP主 {up_name} (UID {uid}) 直连及 RSSHub 降级均失败 ({fb_err})")

    return up_fetched, used_fallback


_TECH_TIDS = {36, 95, 122, 188, 201, 207, 208, 209, 229, 230, 231, 232, 233}
_TECH_KEYWORDS = ("科技", "计算机", "数码", "科学", "软件", "AI", "人工智能", "编程", "开源")


def _add_bili_video_items(
    raw_list: list[dict[str, Any]],
    now: datetime,
    cutoff: datetime,
    default_author: str,
    items_by_id: dict[str, RawItem],
) -> int:
    added = 0
    for v in raw_list:
        item = _parse_bili_video_item(v, now=now, cutoff=cutoff, default_author=default_author)
        if item and item.id not in items_by_id:
            items_by_id[item.id] = item
            added += 1
    return added


def _fetch_ranking_direct(
    client: httpx.Client,
    rid: Any,
    wbi_keys: tuple[str, str] | None,
    max_rank: int,
    now: datetime,
    cutoff: datetime,
    items_by_id: dict[str, RawItem],
) -> tuple[bool, int]:
    try:
        rank_params: dict[str, Any] = {"rid": rid, "type": "all"}
        if wbi_keys:
            rank_params = sign_wbi_params(rank_params, wbi_keys[0], wbi_keys[1])
        resp = client.get("https://api.bilibili.com/x/web-interface/ranking/v2", params=rank_params)
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("code") == 0:
            vlist = (payload.get("data") or {}).get("list") or []
            return True, _add_bili_video_items(vlist[:max_rank], now, cutoff, "B站科技区", items_by_id)
        logger.warning("B站科技区热门 rid=%s 返回 code=%s", rid, payload.get("code"))
    except Exception as exc:
        logger.warning("B站科技区热门 rid=%s 异常: %s", rid, exc)

    try:
        time.sleep(1.0)
        dyn_resp = client.get("https://api.bilibili.com/x/web-interface/dynamic/region", params={"rid": rid, "ps": max_rank})
        dyn_resp.raise_for_status()
        dyn_payload = dyn_resp.json()
        if dyn_payload.get("code") == 0:
            archives = (dyn_payload.get("data") or {}).get("archives") or []
            added = _add_bili_video_items(archives[:max_rank], now, cutoff, "B站科技区", items_by_id)
            if added > 0:
                return True, added
    except Exception as exc:
        logger.warning("B站科技区动态降级异常: %s", exc)

    try:
        pop_resp = client.get("https://api.bilibili.com/x/web-interface/popular", params={"ps": 50, "pn": 1})
        pop_resp.raise_for_status()
        pop_payload = pop_resp.json()
        if pop_payload.get("code") == 0:
            filtered = [
                v for v in ((pop_payload.get("data") or {}).get("list") or [])
                if safe_int(v.get("tid")) in _TECH_TIDS
                or any(k in (v.get("tname") or "") or k in (v.get("title") or "") for k in _TECH_KEYWORDS)
            ][:max_rank]
            added = _add_bili_video_items(filtered, now, cutoff, "B站综合热门", items_by_id)
            if added > 0:
                return True, added
    except Exception as exc:
        logger.warning("B站综合热门降级异常: %s", exc)

    return False, 0


def _fetch_tech_ranking(
    client: httpx.Client,
    cfg: RuntimeConfig,
    bili_cfg: dict[str, Any],
    wbi_keys: tuple[str, str] | None,
    mirrors: list[str],
    now: datetime,
    cutoff: datetime,
    items_by_id: dict[str, RawItem],
    errors: list[str],
    rsshub_client: httpx.Client | None = None,
) -> tuple[int, bool]:
    rids = bili_cfg.get("ranking_rids", [188])
    max_rank = int(bili_cfg.get("max_ranking_items", 15))
    rank_fetched = 0
    used_fallback = False

    for rid in rids:
        direct_ok, added = _fetch_ranking_direct(client, rid, wbi_keys, max_rank, now, cutoff, items_by_id)
        rank_fetched += added
        if not direct_ok:
            used_fallback = True
            fb_items, mirror_used, fb_err = _fetch_rsshub_fallback(
                rsshub_client or client,
                mirrors,
                f"/bilibili/ranking/{rid}/3/1",
                "B站科技区",
                "B站科技热门",
                cutoff,
                max_rank,
                cfg=cfg,
            )
            if mirror_used:
                for it in fb_items:
                    if it.id not in items_by_id:
                        items_by_id[it.id] = it
                        rank_fetched += 1
            else:
                errors.append(f"B站科技区热门(rid={rid}) 直连及 RSSHub 降级均失败 ({fb_err})")

    return rank_fetched, used_fallback


def _enrich_ai_conclusions(
    client: httpx.Client,
    items: list[RawItem],
    wbi_keys: tuple[str, str],
    max_ai: int,
) -> int:
    enriched = 0
    for item in items[:max_ai]:
        bvid = item.id.split(":", 1)[-1]
        cid = safe_int(item.metrics.get("cid"))
        mid = safe_int(item.metrics.get("mid"))
        if not cid and bvid.startswith("BV"):
            try:
                vresp = client.get(
                    "https://api.bilibili.com/x/web-interface/view",
                    params={"bvid": bvid},
                    timeout=10.0,
                )
                vdata = vresp.json().get("data") or {}
                cid = safe_int(vdata.get("cid"))
                mid = mid or safe_int((vdata.get("owner") or {}).get("mid"))
            except Exception as exc:
                logger.debug("B站视频 cid 查询失败 (%s): %s", bvid, exc)
        conclusion = _fetch_ai_conclusion(client, bvid, cid, mid, wbi_keys)
        if conclusion:
            item.extra_context = conclusion
            enriched += 1
    return enriched


def _apply_bilibili_cookies(client: httpx.Client, raw_cookie: str) -> None:
    """Bind Bilibili cookies strictly to .bilibili.com so they are never sent to third-party mirrors."""
    for part in raw_cookie.split(";"):
        part = part.strip()
        if not part or "=" not in part:
            continue
        k, v = part.split("=", 1)
        k = k.strip()
        if k:
            client.cookies.set(k, v.strip(), domain=".bilibili.com")


def fetch_bilibili(cfg: RuntimeConfig, lookback_days: int = 7) -> tuple[list[RawItem], SourceStatus]:
    bili_cfg: dict[str, Any] = cfg.bilibili
    if not bili_cfg.get("enabled", True):
        return [], SourceStatus(platform="bilibili", status="disabled")

    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(days=lookback_days)
    mirrors = cfg.ordered_rsshub_mirrors(bili_cfg.get("rsshub_mirrors", ["https://rsshub.app"]))

    headers = dict(BILI_HEADERS)

    errors: list[str] = []
    notes: list[str] = []
    items_by_id: dict[str, RawItem] = {}
    used_fallback = False

    if not cfg.bilibili_cookie:
        notes.append("未配置 BILIBILI_COOKIE（海外机房直连可能触发风控，触发时将自动降级至 RSSHub）")

    with (
        httpx.Client(follow_redirects=True, timeout=15.0, headers=headers) as client,
        httpx.Client(follow_redirects=True, timeout=15.0) as rsshub_client,
    ):
        if cfg.bilibili_cookie:
            _apply_bilibili_cookies(client, cfg.bilibili_cookie)
        else:
            _warm_up_anonymous_cookies(client)
        wbi_keys = _fetch_wbi_keys(client)

        up_fetched, up_fb = _fetch_up_videos(
            client, cfg, bili_cfg, wbi_keys, mirrors, cutoff, items_by_id, errors,
            rsshub_client=rsshub_client,
        )
        used_fallback = used_fallback or up_fb
        notes.append(f"关注 UP 主获取 {up_fetched} 条近 {lookback_days} 天视频")

        if bili_cfg.get("fetch_tech_ranking", True):
            rank_fetched, rank_fb = _fetch_tech_ranking(
                client, cfg, bili_cfg, wbi_keys, mirrors, now, cutoff, items_by_id, errors,
                rsshub_client=rsshub_client,
            )
            used_fallback = used_fallback or rank_fb
            notes.append(f"科技分区热门获取 {rank_fetched} 条")

        items = sorted(items_by_id.values(), key=lambda x: x.score_hint, reverse=True)
        if cfg.bilibili_cookie and wbi_keys and bili_cfg.get("fetch_ai_conclusion", True):
            max_ai = int(bili_cfg.get("max_ai_conclusions", 6))
            enriched = _enrich_ai_conclusions(client, items, wbi_keys, max_ai)
            if enriched:
                notes.append(f"B站 AI 总结增强 {enriched} 条")

    if used_fallback:
        notes.append("部分 B 站请求已自动通过 RSSHub 镜像降级完成")

    if not items and errors:
        status_val = "failed"
    elif errors or used_fallback:
        status_val = "degraded"
    else:
        status_val = "ok"

    return items, SourceStatus(
        platform="bilibili",
        status=status_val,
        fetched_count=len(items),
        notes=notes,
        errors=errors[:5],
    )
