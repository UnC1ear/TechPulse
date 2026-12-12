# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import datetime
from typing import Any

from jinja2 import BaseLoader, Environment

from src.models import (
    AINewsAlertBatchSchema,
    AINewsBriefSchema,
    AINewsItem,
    MonitorSourceStatus,
)
from src.utils import safe_hex_color, safe_http_url

IMPORTANCE_STYLES: dict[str, dict[str, str]] = {
    "high": {"label": "🔥 重磅", "bg": "#fef2f2", "fg": "#b91c1c", "border": "#ef4444"},
    "medium": {"label": "⚡ 更新", "bg": "#eff6ff", "fg": "#1d4ed8", "border": "#3b82f6"},
    "normal": {"label": "📌 动态", "bg": "#f3f4f6", "fg": "#374151", "border": "#9ca3af"},
}

CHANNEL_STYLES: dict[str, dict[str, str]] = {
    "official_web": {"label": "🌐 官网资讯", "bg": "#ecfdf5", "fg": "#047857", "cta": "查看官网原文 ↗"},
    "x": {"label": "𝕏 官方动态", "bg": "#f3f4f6", "fg": "#111827", "cta": "查看 X 原帖 ↗"},
    "github": {"label": "📦 GitHub 开源", "bg": "#f1f5f9", "fg": "#0f172a", "cta": "查看 GitHub 仓库/发布 ↗"},
    "huggingface": {"label": "🤗 HuggingFace 模型", "bg": "#fefce8", "fg": "#a16207", "cta": "查看 HuggingFace 模型页 ↗"},
}

REGION_STYLES: dict[str, dict[str, str]] = {
    "cn": {"label": "🇨🇳 中国", "bg": "#fef2f2", "fg": "#991b1b"},
    "global": {"label": "🌍 海外", "bg": "#eff6ff", "fg": "#1e40af"},
}

STATUS_BADGES: dict[str, dict[str, str]] = {
    "ok": {"text": "正常", "bg": "#dcfce7", "fg": "#166534"},
    "degraded": {"text": "降级", "bg": "#fef9c3", "fg": "#854d0e"},
    "failed": {"text": "失败", "bg": "#fee2e2", "fg": "#991b1b"},
    "disabled": {"text": "禁用", "bg": "#f3f4f6", "fg": "#4b5563"},
}

LAB_SHORT_NAMES: dict[str, str] = {
    "claude": "Claude",
    "gemini": "Gemini",
    "openai": "OpenAI",
    "grok": "Grok",
    "deepseek": "DeepSeek",
    "qwen": "Qwen",
    "kimi": "Kimi",
    "zhipu": "智谱GLM",
    "bytedance_seed": "字节Seed",
    "minimax": "MiniMax",
}

ALERT_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{{ title }} · {{ time_str }}</title>
</head>
<body style="margin:0;padding:0;background-color:#f3f4f6;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif;color:#111827;line-height:1.65;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#f3f4f6;padding:20px 10px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:680px;background-color:#ffffff;border-radius:12px;overflow:hidden;border:1px solid #e5e7eb;">
          <!-- Header -->
          <tr>
            <td style="background:linear-gradient(135deg,#111827 0%,#1f2937 60%,#312e81 100%);background-color:#111827;padding:24px;color:#ffffff;">
              <div style="font-size:12px;letter-spacing:1.2px;text-transform:uppercase;color:#a5b4fc;margin-bottom:6px;">
                AI LAB REAL-TIME ALERT · {{ time_str }}
              </div>
              <h1 style="margin:0;font-size:22px;font-weight:700;color:#ffffff;line-height:1.3;">
                ⚡ {{ title }}（{{ entries | length }} 条新动态）
              </h1>
              {% if overview %}
              <p style="margin:10px 0 0 0;font-size:14px;color:#e5e7eb;line-height:1.6;">
                {{ overview }}
              </p>
              {% endif %}
            </td>
          </tr>

          <!-- News Cards -->
          <tr>
            <td style="padding:20px 24px 8px 24px;">
              {% for entry in entries %}
              {% set item = entry.item %}
              {% set brief = entry.brief %}
              {% set imp = importance_styles.get(brief.importance, importance_styles['medium']) %}
              {% set ch = channel_styles.get(item.channel, channel_styles['official_web']) %}
              {% set reg = region_styles.get(item.region, region_styles['global']) %}
              {% set lcolor = safe_hex_color(item.lab_color) %}
              {% set href = safe_http_url(item.url) %}
              <div style="background-color:#ffffff;border:1px solid #e5e7eb;border-left:4px solid {{ lcolor }};border-radius:8px;padding:16px;margin-bottom:16px;">
                <div style="margin-bottom:8px;">
                  <span style="display:inline-block;font-size:11px;font-weight:700;color:#ffffff;background-color:{{ lcolor }};padding:2px 8px;border-radius:4px;margin-right:6px;">
                    {{ item.lab_name }}
                  </span>
                  <span style="display:inline-block;font-size:11px;font-weight:600;color:{{ reg.fg }};background-color:{{ reg.bg }};padding:2px 7px;border-radius:4px;margin-right:6px;">
                    {{ reg.label }}
                  </span>
                  <span style="display:inline-block;font-size:11px;font-weight:600;color:{{ ch.fg }};background-color:{{ ch.bg }};padding:2px 8px;border-radius:4px;margin-right:6px;">
                    {{ ch.label }} · {{ item.source_name }}
                  </span>
                  <span style="display:inline-block;font-size:11px;font-weight:600;color:{{ imp.fg }};background-color:{{ imp.bg }};padding:2px 8px;border-radius:4px;">
                    {{ imp.label }}
                  </span>
                </div>

                <div style="font-size:16px;font-weight:700;color:#111827;margin-bottom:4px;line-height:1.4;">
                  {{ brief.headline_zh }}
                </div>
                {% if brief.headline_zh != item.title %}
                <div style="font-size:12px;color:#6b7280;margin-bottom:8px;">
                  原标题：{{ item.title }}
                </div>
                {% endif %}

                {% if item.published_at %}
                <div style="font-size:12px;color:#9ca3af;margin-bottom:8px;">
                  发布时间：{{ entry.published_str }}
                </div>
                {% endif %}

                <div style="font-size:14px;color:#1f2937;margin-bottom:10px;">
                  {{ brief.summary_zh }}
                </div>

                {% if brief.key_points %}
                <div style="background-color:#f9fafb;border-radius:6px;padding:10px 12px;margin-bottom:10px;">
                  <div style="font-size:12px;font-weight:700;color:#374151;margin-bottom:4px;">核心要点</div>
                  <ul style="margin:0;padding-left:18px;font-size:13px;color:#374151;">
                    {% for pt in brief.key_points %}
                    <li style="margin-bottom:3px;">{{ pt }}</li>
                    {% endfor %}
                  </ul>
                </div>
                {% endif %}

                {% if entry.raw_excerpt %}
                <div style="font-size:12.5px;color:#4b5563;background-color:#f8fafc;border-left:3px solid #cbd5e1;padding:8px 10px;border-radius:4px;margin-bottom:10px;">
                  <div style="font-size:11px;font-weight:600;color:#64748b;margin-bottom:2px;">原文内容摘录</div>
                  {{ entry.raw_excerpt }}
                </div>
                {% endif %}

                {% if href %}
                <div>
                  <a href="{{ href }}" target="_blank" rel="noopener noreferrer" style="display:inline-block;text-decoration:none;font-size:12.5px;font-weight:600;color:#ffffff;background-color:{{ lcolor }};padding:6px 12px;border-radius:6px;">
                    {{ ch.cta }}
                  </a>
                </div>
                {% endif %}
              </div>
              {% endfor %}
            </td>
          </tr>

          <!-- Monitor Health Footer -->
          <tr>
            <td style="padding:16px 24px;background-color:#f9fafb;border-top:1px solid #e5e7eb;">
              <div style="font-size:12.5px;font-weight:700;color:#374151;margin-bottom:8px;">
                📡 本次巡检状态（成功 {{ ok_count }} / 降级 {{ degraded_count }} / 失败 {{ failed_count }}）
              </div>
              {% if problem_statuses %}
              <div style="font-size:12px;color:#991b1b;margin-bottom:8px;">
                {% for st in problem_statuses %}
                <div>⚠ {{ st.lab_name }} · {{ st.source_name }}（{{ status_badges.get(st.status, status_badges['failed']).text }}）：{{ st.error }}</div>
                {% endfor %}
              </div>
              {% endif %}
              {% if llm_warnings %}
              <div style="font-size:12px;color:#92400e;margin-bottom:8px;">
                摘要提示：{{ llm_warnings | join(' | ') }}
              </div>
              {% endif %}
              <div style="font-size:11px;color:#9ca3af;">
                检测时间：{{ time_str }} · 摘要引擎：{{ model_used }} · 监控覆盖：海外 4 家（Claude/Gemini/OpenAI/Grok）+ 中国 6 家（DeepSeek/Qwen/Kimi/智谱GLM/字节Seed/MiniMax）
              </div>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
</body>
</html>
"""

ALERT_MARKDOWN_TEMPLATE = """## ⚡ {{ title }}（{{ time_str }}）

> {{ overview }}

{% for entry in entries %}
{% set item = entry.item %}
{% set brief = entry.brief %}
{% set imp = importance_styles.get(brief.importance, importance_styles['medium']) %}
{% set ch = channel_styles.get(item.channel, channel_styles['official_web']) %}
{% set reg = region_styles.get(item.region, region_styles['global']) %}
### [{{ reg.label }} · {{ item.lab_name }} · {{ ch.label }}] {{ brief.headline_zh }}

- **重要程度**：{{ imp.label }}
- **来源**：{{ item.source_name }}{% if entry.published_str %} · {{ entry.published_str }}{% endif %}
- **核心摘要**：{{ brief.summary_zh }}
{% if brief.key_points %}- **核心要点**：
{% for pt in brief.key_points %}  - {{ pt }}
{% endfor %}{% endif %}{% if entry.raw_excerpt %}- **原文摘录**：{{ entry.raw_excerpt }}
{% endif %}- **原文链接**：{{ item.url }}

{% endfor %}
---
*检测时间：{{ time_str }} · 摘要引擎：`{{ model_used }}` · 巡检正常 {{ ok_count }} / 降级 {{ degraded_count }} / 失败 {{ failed_count }}*
"""


def build_alert_subject(
    items: list[AINewsItem],
    briefs: dict[str, AINewsBriefSchema],
    title: str = "AI 大厂实时资讯快讯",
) -> str:
    if not items:
        return f"【{title}】暂无新资讯"

    if len(items) == 1:
        it = items[0]
        lab_short = LAB_SHORT_NAMES.get(it.lab_id, it.lab_name)
        brief = briefs.get(it.id)
        headline = (brief.headline_zh if brief else it.title).strip()
        if len(headline) > 55:
            headline = headline[:52] + "..."
        return f"【AI快讯 · {lab_short}】{headline}"

    labs_ordered: list[str] = []
    for it in items:
        short = LAB_SHORT_NAMES.get(it.lab_id, it.lab_name)
        if short not in labs_ordered:
            labs_ordered.append(short)
    labs_text = " / ".join(labs_ordered[:3])
    suffix = " 等" if len(labs_ordered) > 3 else ""
    return f"【AI快讯】{labs_text}{suffix} {len(items)} 条新资讯"


def render_ai_alert(
    items: list[AINewsItem],
    batch: AINewsAlertBatchSchema,
    statuses: list[MonitorSourceStatus],
    title: str,
    model_used: str,
    llm_warnings: list[str],
    now: datetime,
) -> tuple[str, str, str, str]:
    """Return (subject, html_body, markdown_body, plain_body)."""
    brief_map: dict[str, AINewsBriefSchema] = {b.id: b for b in batch.items}

    entries: list[dict[str, Any]] = []
    for item in items:
        brief = brief_map.get(item.id)
        if brief is None:
            snippet = (item.content or item.title).strip()
            brief = AINewsBriefSchema(
                id=item.id,
                headline_zh=item.title,
                summary_zh=snippet[:280] + ("..." if len(snippet) > 280 else ""),
                key_points=[],
                importance="medium",
            )
            brief_map[item.id] = brief

        raw_excerpt = (item.content or "").strip()
        if len(raw_excerpt) > 500:
            raw_excerpt = raw_excerpt[:497].rstrip() + "..."
        if raw_excerpt == brief.summary_zh:
            raw_excerpt = ""

        published_str = ""
        if item.published_at:
            published_str = item.published_at.astimezone(now.tzinfo).strftime("%Y-%m-%d %H:%M %Z").strip()

        entries.append(
            {
                "item": item,
                "brief": brief,
                "raw_excerpt": raw_excerpt,
                "published_str": published_str,
            }
        )

    ok_count = sum(1 for s in statuses if s.status == "ok")
    degraded_count = sum(1 for s in statuses if s.status == "degraded")
    failed_count = sum(1 for s in statuses if s.status == "failed")
    problem_statuses = [s for s in statuses if s.status in ("degraded", "failed") and s.error]

    env = Environment(loader=BaseLoader(), autoescape=True)
    md_env = Environment(loader=BaseLoader(), autoescape=False)

    context: dict[str, Any] = {
        "title": title,
        "time_str": now.strftime("%Y-%m-%d %H:%M %Z").strip(),
        "overview": batch.overview,
        "entries": entries,
        "statuses": statuses,
        "ok_count": ok_count,
        "degraded_count": degraded_count,
        "failed_count": failed_count,
        "problem_statuses": problem_statuses,
        "model_used": model_used,
        "llm_warnings": llm_warnings,
        "importance_styles": IMPORTANCE_STYLES,
        "channel_styles": CHANNEL_STYLES,
        "region_styles": REGION_STYLES,
        "status_badges": STATUS_BADGES,
        "safe_http_url": safe_http_url,
        "safe_hex_color": safe_hex_color,
    }

    subject = build_alert_subject(items, brief_map, title=title)
    html_body = env.from_string(ALERT_HTML_TEMPLATE).render(**context)
    markdown_body = md_env.from_string(ALERT_MARKDOWN_TEMPLATE).render(**context).strip() + "\n"
    plain_body = markdown_body
    return subject, html_body, markdown_body, plain_body
