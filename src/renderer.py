# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

from datetime import datetime
from typing import Any

from jinja2 import Environment, BaseLoader

from src.models import SourceStatus, WeeklyDigestSchema
from src.utils import safe_http_url

PLATFORM_STYLES: dict[str, dict[str, str]] = {
    "github": {"label": "GitHub", "bg": "#1f2937", "fg": "#ffffff"},
    "youtube": {"label": "YouTube", "bg": "#dc2626", "fg": "#ffffff"},
    "bilibili": {"label": "Bilibili", "bg": "#00a1d6", "fg": "#ffffff"},
}

STATUS_BADGES: dict[str, dict[str, str]] = {
    "ok": {"text": "正常", "bg": "#dcfce7", "fg": "#166534"},
    "degraded": {"text": "部分降级", "bg": "#fef9c3", "fg": "#854d0e"},
    "failed": {"text": "抓取失败", "bg": "#fee2e2", "fg": "#991b1b"},
    "disabled": {"text": "已禁用", "bg": "#f3f4f6", "fg": "#4b5563"},
}

HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{{ title }} · {{ date_str }}</title>
</head>
<body style="margin:0;padding:0;background-color:#f3f4f6;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI','PingFang SC','Hiragino Sans GB','Microsoft YaHei',sans-serif;color:#111827;line-height:1.65;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background-color:#f3f4f6;padding:20px 10px;">
    <tr>
      <td align="center">
        <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:680px;background-color:#ffffff;border-radius:12px;overflow:hidden;border:1px solid #e5e7eb;">
          <!-- Header -->
          <tr>
            <td style="background:linear-gradient(135deg,#0f172a 0%,#1e3a8a 100%);background-color:#0f172a;padding:28px 24px;color:#ffffff;">
              <div style="font-size:12px;letter-spacing:1.2px;text-transform:uppercase;color:#93c5fd;margin-bottom:6px;">
                WEEKLY TECH DIGEST · {{ date_str }}
              </div>
              <h1 style="margin:0;font-size:24px;font-weight:700;color:#ffffff;line-height:1.3;">
                {{ title }}
              </h1>
              <p style="margin:12px 0 0 0;font-size:14px;color:#e2e8f0;line-height:1.6;">
                {{ digest.week_summary }}
              </p>
            </td>
          </tr>

          <!-- Top 3 Picks -->
          {% if digest.top_picks %}
          <tr>
            <td style="padding:24px 24px 8px 24px;">
              <div style="font-size:16px;font-weight:700;color:#b45309;margin-bottom:14px;padding-bottom:8px;border-bottom:2px solid #fde68a;">
                🔥 本周 Top {{ digest.top_picks | length }} 必看
              </div>
              {% for item in digest.top_picks %}
              <div style="background-color:#fffbeb;border:1px solid #fde68a;border-left:4px solid #f59e0b;border-radius:8px;padding:16px;margin-bottom:14px;">
                <div style="font-size:16px;font-weight:700;color:#111827;margin-bottom:6px;">
                  {{ loop.index }}. {{ item.title }}
                </div>
                <div style="font-size:13px;font-weight:600;color:#92400e;margin-bottom:8px;">
                  💡 {{ item.one_liner }}
                </div>
                <div style="font-size:14px;color:#374151;margin-bottom:8px;">
                  {{ item.analysis }}
                </div>
                <div style="font-size:13px;color:#4b5563;background-color:#ffffff;padding:8px 10px;border-radius:6px;margin-bottom:10px;">
                  <strong>值得关注：</strong>{{ item.why_it_matters }}
                </div>
                <div>
                  {% for tag in item.tags %}
                  <span style="display:inline-block;font-size:11px;color:#4b5563;background-color:#f3f4f6;border-radius:4px;padding:2px 7px;margin:0 4px 4px 0;">#{{ tag }}</span>
                  {% endfor %}
                </div>
                <div style="margin-top:8px;">
                  {% for src in item.sources %}
                  {% set pstyle = platform_styles.get(src.platform, platform_styles['github']) %}
                  {% set href = safe_http_url(src.url) %}
                  {% if href %}
                  <a href="{{ href }}" target="_blank" rel="noopener noreferrer" style="display:inline-block;text-decoration:none;font-size:12px;font-weight:600;color:{{ pstyle.fg }};background-color:{{ pstyle.bg }};padding:4px 10px;border-radius:4px;margin:4px 6px 0 0;">
                    {{ pstyle.label }} · {{ src.label }} ↗
                  </a>
                  {% endif %}
                  {% endfor %}
                </div>
              </div>
              {% endfor %}
            </td>
          </tr>
          {% endif %}

          <!-- Domain Sections -->
          {% for section in digest.sections %}
          {% if section.items %}
          <tr>
            <td style="padding:16px 24px 8px 24px;">
              <div style="font-size:16px;font-weight:700;color:#1e3a8a;margin-bottom:14px;padding-bottom:8px;border-bottom:2px solid #dbeafe;">
                📌 {{ section.topic }}
              </div>
              {% for item in section.items %}
              <div style="background-color:#ffffff;border:1px solid #e5e7eb;border-radius:8px;padding:15px;margin-bottom:12px;">
                <div style="font-size:15px;font-weight:700;color:#111827;margin-bottom:5px;">
                  {{ item.title }}
                </div>
                <div style="font-size:13px;font-weight:600;color:#1d4ed8;margin-bottom:8px;">
                  {{ item.one_liner }}
                </div>
                <div style="font-size:13.5px;color:#374151;margin-bottom:8px;">
                  {{ item.analysis }}
                </div>
                <div style="font-size:12.5px;color:#4b5563;background-color:#f9fafb;padding:7px 10px;border-radius:6px;margin-bottom:8px;">
                  <strong>实践价值：</strong>{{ item.why_it_matters }}
                </div>
                <div>
                  {% for tag in item.tags %}
                  <span style="display:inline-block;font-size:11px;color:#4b5563;background-color:#f3f4f6;border-radius:4px;padding:2px 7px;margin:0 4px 4px 0;">#{{ tag }}</span>
                  {% endfor %}
                </div>
                <div style="margin-top:8px;">
                  {% for src in item.sources %}
                  {% set pstyle = platform_styles.get(src.platform, platform_styles['github']) %}
                  {% set href = safe_http_url(src.url) %}
                  {% if href %}
                  <a href="{{ href }}" target="_blank" rel="noopener noreferrer" style="display:inline-block;text-decoration:none;font-size:12px;font-weight:600;color:{{ pstyle.fg }};background-color:{{ pstyle.bg }};padding:4px 10px;border-radius:4px;margin:4px 6px 0 0;">
                    {{ pstyle.label }} · {{ src.label }} ↗
                  </a>
                  {% endif %}
                  {% endfor %}
                </div>
              </div>
              {% endfor %}
            </td>
          </tr>
          {% endif %}
          {% endfor %}

          <!-- Source Health & Alert Footer -->
          <tr>
            <td style="padding:20px 24px;background-color:#f9fafb;border-top:1px solid #e5e7eb;">
              <div style="font-size:13px;font-weight:700;color:#374151;margin-bottom:10px;">
                📡 数据源运行状态与告警
              </div>
              <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="font-size:12px;color:#4b5563;">
                {% for st in statuses %}
                {% set badge = status_badges.get(st.status, status_badges['ok']) %}
                <tr>
                  <td style="padding:5px 0;vertical-align:top;width:85px;font-weight:600;color:#111827;">
                    {{ platform_styles.get(st.platform, {'label': st.platform}).label }}
                  </td>
                  <td style="padding:5px 6px;vertical-align:top;width:72px;">
                    <span style="display:inline-block;padding:1px 7px;border-radius:10px;font-size:11px;font-weight:600;background-color:{{ badge.bg }};color:{{ badge.fg }};">
                      {{ badge.text }}
                    </span>
                  </td>
                  <td style="padding:5px 0;vertical-align:top;">
                    抓取 {{ st.fetched_count }} 条（去重后 {{ st.kept_count }} 条）
                    {% if st.notes %}
                    <div style="color:#6b7280;margin-top:2px;">{{ st.notes | join('；') }}</div>
                    {% endif %}
                    {% if st.errors %}
                    <div style="color:#b91c1c;margin-top:3px;">⚠ {{ st.errors | join(' | ') }}</div>
                    {% endif %}
                  </td>
                </tr>
                {% endfor %}
              </table>
              {% if llm_warnings %}
              <div style="margin-top:10px;padding:8px 10px;background-color:#fef2f2;border:1px solid #fecaca;border-radius:6px;font-size:12px;color:#991b1b;">
                <strong>摘要引擎告警：</strong>{{ llm_warnings | join(' | ') }}
              </div>
              {% endif %}
              <div style="margin-top:12px;font-size:11px;color:#9ca3af;">
                生成时间：{{ generated_at }} · 摘要模型：{{ model_used }}{% if runner_label %} · 由 {{ runner_label }} 自动构建{% endif %}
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

MARKDOWN_TEMPLATE = """# {{ title }}（{{ date_str }}）

> {{ digest.week_summary }}

{% if digest.top_picks %}
## 🔥 本周 Top {{ digest.top_picks | length }} 必看

{% for item in digest.top_picks %}
### {{ loop.index }}. {{ item.title }}

- **核心亮点**：{{ item.one_liner }}
- **技术解读**：{{ item.analysis }}
- **值得关注**：{{ item.why_it_matters }}
- **标签**：{% for tag in item.tags %}`{{ tag }}` {% endfor %}
- **来源**：{% for src in item.sources %}[{{ platform_styles.get(src.platform, {'label': src.platform}).label }} · {{ src.label }}]({{ src.url }}){% if not loop.last %} | {% endif %}{% endfor %}

{% endfor %}
{% endif %}

{% for section in digest.sections %}
{% if section.items %}
## 📌 {{ section.topic }}

{% for item in section.items %}
### {{ item.title }}

- **核心亮点**：{{ item.one_liner }}
- **技术解读**：{{ item.analysis }}
- **实践价值**：{{ item.why_it_matters }}
- **标签**：{% for tag in item.tags %}`{{ tag }}` {% endfor %}
- **来源**：{% for src in item.sources %}[{{ platform_styles.get(src.platform, {'label': src.platform}).label }} · {{ src.label }}]({{ src.url }}){% if not loop.last %} | {% endif %}{% endfor %}

{% endfor %}
{% endif %}
{% endfor %}

---

## 📡 数据源运行状态与告警

{% for st in statuses %}
- **{{ platform_styles.get(st.platform, {'label': st.platform}).label }}**（`{{ st.status }}`）：抓取 {{ st.fetched_count }} 条，去重后 {{ st.kept_count }} 条{% if st.notes %}；{{ st.notes | join('；') }}{% endif %}{% if st.errors %}；⚠ 告警：{{ st.errors | join(' | ') }}{% endif %}
{% endfor %}
{% if llm_warnings %}
- **摘要引擎告警**：{{ llm_warnings | join(' | ') }}
{% endif %}

*生成时间：{{ generated_at }} · 摘要模型：`{{ model_used }}`*
"""


def render_digest(
    digest: WeeklyDigestSchema,
    statuses: list[SourceStatus],
    title: str,
    model_used: str,
    llm_warnings: list[str],
    now: datetime,
    runner_label: str = "",
) -> tuple[str, str, str]:
    """Return (html_body, markdown_body, plain_text_body)."""
    env = Environment(loader=BaseLoader(), autoescape=True)
    md_env = Environment(loader=BaseLoader(), autoescape=False)

    context: dict[str, Any] = {
        "title": title,
        "date_str": now.strftime("%Y-%m-%d"),
        "generated_at": now.strftime("%Y-%m-%d %H:%M %Z").strip(),
        "digest": digest,
        "statuses": statuses,
        "model_used": model_used,
        "llm_warnings": llm_warnings,
        "runner_label": runner_label,
        "platform_styles": PLATFORM_STYLES,
        "status_badges": STATUS_BADGES,
        "safe_http_url": safe_http_url,
    }

    html_body = env.from_string(HTML_TEMPLATE).render(**context)
    markdown_body = md_env.from_string(MARKDOWN_TEMPLATE).render(**context).strip() + "\n"
    plain_text_body = markdown_body
    return html_body, markdown_body, plain_text_body
