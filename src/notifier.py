# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import html
import logging
from typing import Any
from urllib.parse import urlsplit

import httpx

from src.config import RuntimeConfig
from src.utils import safe_http_url

logger = logging.getLogger(__name__)


def _truncate(text: str, limit: int) -> str:
    clean = (text or "").strip()
    if len(clean) <= limit:
        return clean
    return clean[: max(0, limit - 3)].rstrip() + "..."


def detect_webhook_kind(url: str) -> str:
    """Identify the target platform from a webhook URL."""
    parts = urlsplit((url or "").strip())
    host = parts.netloc.lower()
    path = parts.path.lower()
    if ("discord.com" in host or "discordapp.com" in host) and "/api/webhooks/" in path:
        return "discord"
    if "hooks.slack.com" in host:
        return "slack"
    if ("open.feishu.cn" in host or "open.larksuite.com" in host) and "/open-apis/bot/v2/hook/" in path:
        return "feishu"
    if "oapi.dingtalk.com" in host and "/robot/send" in path:
        return "dingtalk"
    if "api.day.app" in host:
        return "bark"
    return "generic"


def _build_markdown_summary(
    *,
    title: str,
    overview: str,
    items: list[dict[str, str]],
    report_url: str = "",
    max_items: int = 8,
    max_chars: int = 3500,
) -> str:
    lines: list[str] = [f"## {title}"]
    if overview:
        lines.append(f"\n> {overview.strip()}")
    if items:
        lines.append("")
        for idx, item in enumerate(items[:max_items], start=1):
            item_title = (item.get("title") or "Untitled").strip()
            item_url = safe_http_url(item.get("url"))
            item_meta = (item.get("meta") or "").strip()
            item_summary = _truncate(item.get("summary") or "", 180)
            prefix = f"[{item_meta}] " if item_meta else ""
            if item_url:
                lines.append(f"{idx}. **{prefix}[{item_title}]({item_url})**")
            else:
                lines.append(f"{idx}. **{prefix}{item_title}**")
            if item_summary:
                lines.append(f"   {item_summary}")
        if len(items) > max_items:
            lines.append(f"\n*...and {len(items) - max_items} more items.*")
    safe_report_url = safe_http_url(report_url)
    if safe_report_url:
        lines.append(f"\n[View Full Report]({safe_report_url})")
    return _truncate("\n".join(lines), max_chars)


def build_webhook_payload(
    kind: str,
    *,
    event: str,
    title: str,
    overview: str,
    items: list[dict[str, str]],
    markdown_body: str,
    report_url: str = "",
) -> dict[str, Any]:
    """Build a platform-specific JSON payload with safe size limits."""
    safe_title = _truncate(title, 200)
    safe_overview = _truncate(overview, 800)
    safe_report_url = safe_http_url(report_url)

    if kind == "discord":
        fields: list[dict[str, Any]] = []
        for item in items[:6]:
            name = _truncate(
                f"{item.get('meta', '').strip()} · {item.get('title', '').strip()}".strip(" ·") or "Update",
                240,
            )
            val_parts = []
            if item.get("summary"):
                val_parts.append(_truncate(item["summary"], 300))
            item_url = safe_http_url(item.get("url"))
            if item_url:
                val_parts.append(f"[Link]({item_url})")
            fields.append(
                {
                    "name": name,
                    "value": _truncate("\n".join(val_parts) or "-", 950),
                    "inline": False,
                }
            )
        embed: dict[str, Any] = {
            "title": safe_title,
            "description": _truncate(safe_overview or "New TechPulse update", 3800),
            "color": 0xEF4444 if event == "ai_news" else 0x2563EB,
        }
        if safe_report_url:
            embed["url"] = safe_report_url
        if fields:
            embed["fields"] = fields
        return {"username": "TechPulse", "embeds": [embed]}

    if kind == "slack":
        blocks: list[dict[str, Any]] = [
            {
                "type": "header",
                "text": {"type": "plain_text", "text": _truncate(title, 140), "emoji": True},
            }
        ]
        if safe_overview:
            blocks.append(
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": _truncate(safe_overview, 2800)},
                }
            )
        for item in items[:6]:
            meta = f"*{item['meta']}* · " if item.get("meta") else ""
            item_title = item.get("title") or "Update"
            item_url = safe_http_url(item.get("url"))
            if item_url:
                heading = f"{meta}<{item_url}|{item_title}>"
            else:
                heading = f"{meta}{item_title}"
            summary = _truncate(item.get("summary") or "", 400)
            text = f"{heading}\n{summary}".strip()
            blocks.append(
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": _truncate(text, 2800)},
                }
            )
        if safe_report_url:
            blocks.append(
                {
                    "type": "section",
                    "text": {"type": "mrkdwn", "text": f"<{safe_report_url}|Open Full TechPulse Report>"},
                }
            )
        return {"text": safe_title, "blocks": blocks}

    if kind == "feishu":
        md = _build_markdown_summary(
            title=safe_title,
            overview=safe_overview,
            items=items,
            report_url=safe_report_url,
            max_items=8,
            max_chars=3600,
        )
        return {
            "msg_type": "interactive",
            "card": {
                "header": {
                    "title": {"tag": "plain_text", "content": _truncate(title, 100)},
                    "template": "red" if event == "ai_news" else "blue",
                },
                "elements": [{"tag": "markdown", "content": md}],
            },
        }

    if kind == "dingtalk":
        md = _build_markdown_summary(
            title=safe_title,
            overview=safe_overview,
            items=items,
            report_url=safe_report_url,
            max_items=8,
            max_chars=3600,
        )
        return {
            "msgtype": "markdown",
            "markdown": {"title": _truncate(title, 100), "text": md},
        }

    if kind == "bark":
        lines = [safe_overview] if safe_overview else []
        for item in items[:5]:
            lines.append(f"• {item.get('title', '').strip()}")
        payload: dict[str, Any] = {
            "title": _truncate(title, 100),
            "body": _truncate("\n".join(line for line in lines if line) or safe_title, 1200),
            "group": "TechPulse",
        }
        if safe_report_url:
            payload["url"] = safe_report_url
        return payload

    return {
        "event": event,
        "title": title,
        "overview": overview,
        "items": items,
        "markdown": markdown_body,
        "report_url": safe_report_url,
    }


def format_telegram_text(
    title: str,
    overview: str,
    items: list[dict[str, str]],
    report_url: str = "",
) -> str:
    """Format an HTML-safe Telegram Bot message under Telegram's 4096-char limit."""
    parts: list[str] = [f"<b>{html.escape(title)}</b>"]
    if overview:
        parts.append(html.escape(overview.strip()))
    for idx, item in enumerate(items[:8], start=1):
        item_title = html.escape((item.get("title") or "Update").strip())
        meta = html.escape((item.get("meta") or "").strip())
        item_url = (item.get("url") or "").strip()
        summary = html.escape(_truncate(item.get("summary") or "", 180))
        prefix = f"[{meta}] " if meta else ""
        if item_url.startswith(("http://", "https://")):
            line = f"{idx}. {prefix}<a href=\"{html.escape(item_url, quote=True)}\">{item_title}</a>"
        else:
            line = f"{idx}. {prefix}{item_title}"
        if summary:
            line += f"\n{summary}"
        parts.append(line)
    if len(items) > 8:
        parts.append(f"<i>...and {len(items) - 8} more items.</i>")
    if report_url and report_url.startswith(("http://", "https://")):
        parts.append(f"<a href=\"{html.escape(report_url, quote=True)}\">View Full Report</a>")
    text = "\n\n".join(parts)
    if len(text) <= 4000:
        return text
    # Rebuild compactly if oversized so HTML tags are never sliced mid-tag.
    compact = [f"<b>{html.escape(_truncate(title, 200))}</b>"]
    if overview:
        compact.append(html.escape(_truncate(overview, 600)))
    for idx, item in enumerate(items[:4], start=1):
        item_title = html.escape(_truncate(item.get("title") or "Update", 120))
        item_url = (item.get("url") or "").strip()
        if item_url.startswith(("http://", "https://")):
            compact.append(f"{idx}. <a href=\"{html.escape(item_url, quote=True)}\">{item_title}</a>")
        else:
            compact.append(f"{idx}. {item_title}")
    if report_url and report_url.startswith(("http://", "https://")):
        compact.append(f"<a href=\"{html.escape(report_url, quote=True)}\">View Full Report</a>")
    return "\n\n".join(compact)[:4000]


def send_webhooks(
    cfg: RuntimeConfig,
    *,
    event: str,
    title: str,
    overview: str,
    items: list[dict[str, str]],
    markdown_body: str,
    report_url: str = "",
) -> list[str]:
    """Deliver notifications to configured Webhook URLs and Telegram Bot."""
    if not cfg.has_webhooks:
        logger.info("未配置 WEBHOOK_URLS 或 Telegram，跳过 Webhook 推送")
        return []

    delivered: list[str] = []
    errors: list[str] = []

    with httpx.Client(timeout=20.0, follow_redirects=False) as client:
        for raw_url in cfg.webhook_urls:
            parts = urlsplit(raw_url.strip())
            if parts.scheme not in {"http", "https"} or not parts.netloc:
                errors.append(f"invalid webhook URL: {cfg.redact_secret(raw_url)}")
                continue
            kind = detect_webhook_kind(raw_url)
            payload = build_webhook_payload(
                kind,
                event=event,
                title=title,
                overview=overview,
                items=items,
                markdown_body=markdown_body,
                report_url=report_url,
            )
            try:
                resp = client.post(raw_url, json=payload)
                resp.raise_for_status()
                delivered.append(kind)
            except Exception as exc:
                safe_err = cfg.redact_secret(str(exc))
                errors.append(f"{kind} ({type(exc).__name__}): {safe_err}")

        if cfg.telegram_bot_token and cfg.telegram_chat_id:
            api_url = f"https://api.telegram.org/bot{cfg.telegram_bot_token}/sendMessage"
            tg_payload = {
                "chat_id": cfg.telegram_chat_id,
                "text": format_telegram_text(title, overview, items, report_url=report_url),
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            }
            try:
                resp = client.post(api_url, json=tg_payload)
                resp.raise_for_status()
                delivered.append("telegram")
            except Exception as exc:
                safe_err = cfg.redact_secret(str(exc))
                errors.append(f"telegram ({type(exc).__name__}): {safe_err}")

    if errors:
        raise RuntimeError("Webhook 推送失败: " + " | ".join(errors))

    logger.info("Webhook 推送成功: %s", ", ".join(delivered))
    return delivered
