# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import format_datetime
from pathlib import Path
from typing import Literal

from jinja2 import BaseLoader, Environment

from src.utils import SHANGHAI_TZ

ReportKind = Literal["weekly", "ai-news"]

TRACKED_LABS: list[dict[str, str]] = [
    {"name": "Claude", "region": "Global", "color": "#d97757"},
    {"name": "Gemini", "region": "Global", "color": "#2563eb"},
    {"name": "OpenAI", "region": "Global", "color": "#10a37f"},
    {"name": "Grok", "region": "Global", "color": "#111827"},
    {"name": "DeepSeek", "region": "CN", "color": "#4d6bfe"},
    {"name": "Qwen", "region": "CN", "color": "#6366f1"},
    {"name": "Kimi", "region": "CN", "color": "#0ea5e9"},
    {"name": "GLM", "region": "CN", "color": "#2563eb"},
    {"name": "Seed", "region": "CN", "color": "#0284c7"},
    {"name": "MiniMax", "region": "CN", "color": "#e11d48"},
]


@dataclass
class ReportEntry:
    kind: ReportKind
    slug: str
    date_str: str
    title: str
    overview: str
    markdown: str
    html_content: str
    is_sample: bool = False
    item_count: int = 0

    @property
    def rel_path(self) -> str:
        return f"{self.kind}/{self.slug}.html"

    @property
    def kind_label(self) -> str:
        return "Weekly Digest" if self.kind == "weekly" else "AI Lab Alert"


def _slugify(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9\u4e00-\u9fff]+", "-", text.strip().lower()).strip("-")
    return cleaned or "section"


def _format_inline(escaped_text: str) -> str:
    """Format inline Markdown (code, images, links, bare URLs, bold, italic) on HTML-escaped text."""
    stashed: list[str] = []

    def _stash(snippet: str) -> str:
        idx = len(stashed)
        stashed.append(snippet)
        return f"\x00STASH{idx}\x00"

    def _stash_code(match: re.Match[str]) -> str:
        return _stash(f"<code>{match.group(1)}</code>")

    text = re.sub(r"`([^`\n]+)`", _stash_code, escaped_text)

    def _replace_image(match: re.Match[str]) -> str:
        alt = match.group(1)
        src = match.group(2).strip()
        if not src.startswith(("http://", "https://")):
            return alt
        return _stash(
            f'<img src="{src}" alt="{alt}" loading="lazy" '
            'style="max-width:100%;border-radius:10px;margin:8px 0;" />'
        )

    text = re.sub(r"!\[([^\]]*)\]\((https?://[^)\s]+)\)", _replace_image, text)

    def _replace_link(match: re.Match[str]) -> str:
        label = match.group(1)
        href = match.group(2).strip()
        if not href.startswith(("http://", "https://")):
            return label
        return _stash(f'<a href="{href}" target="_blank" rel="noopener noreferrer">{label}</a>')

    text = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", _replace_link, text)

    def _autolink_url(match: re.Match[str]) -> str:
        raw_url = match.group(1)
        trimmed = raw_url.rstrip(".,;:!?)]")
        trailing = raw_url[len(trimmed) :]
        return _stash(f'<a href="{trimmed}" target="_blank" rel="noopener noreferrer">{trimmed}</a>') + trailing

    text = re.sub(
        r"(?<!&quot;)(?<![\"'=])(https?://[^\s<>]+?)(?=\s|$|&quot;|&lt;|&gt;)",
        _autolink_url,
        text,
    )

    text = re.sub(r"\*\*([^*\n]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", text)

    for idx, snippet in enumerate(stashed):
        text = text.replace(f"\x00STASH{idx}\x00", snippet)
    return text


def markdown_to_html(md_text: str) -> str:
    """Convert TechPulse Markdown reports to XSS-safe semantic HTML."""
    escaped = html.escape(md_text or "", quote=True)
    lines = escaped.splitlines()
    out: list[str] = []
    list_stack: list[int] = []
    paragraph_buf: list[str] = []

    def _flush_paragraph() -> None:
        if paragraph_buf:
            joined = " ".join(paragraph_buf)
            out.append(f"<p>{_format_inline(joined)}</p>")
            paragraph_buf.clear()

    def _close_lists(target_depth: int = 0) -> None:
        while len(list_stack) > target_depth:
            list_stack.pop()
            out.append("</ul>")

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            _flush_paragraph()
            _close_lists(0)
            continue

        if re.fullmatch(r"-{3,}", stripped):
            _flush_paragraph()
            _close_lists(0)
            out.append("<hr />")
            continue

        heading_match = re.match(r"^(#{1,4})\s+(.+)$", stripped)
        if heading_match:
            _flush_paragraph()
            _close_lists(0)
            level = len(heading_match.group(1))
            heading_text = heading_match.group(2).strip()
            anchor = _slugify(html.unescape(heading_text))
            out.append(f'<h{level} id="{anchor}">{_format_inline(heading_text)}</h{level}>')
            continue

        if stripped.startswith("&gt;"):
            _flush_paragraph()
            _close_lists(0)
            quote_text = stripped[4:].strip()
            out.append(f"<blockquote><p>{_format_inline(quote_text)}</p></blockquote>")
            continue

        bullet_match = re.match(r"^(\s*)-\s+(.+)$", raw_line)
        if bullet_match:
            _flush_paragraph()
            indent = len(bullet_match.group(1).replace("\t", "  "))
            depth = 2 if indent >= 2 else 1
            if depth > len(list_stack):
                while len(list_stack) < depth:
                    list_stack.append(depth)
                    out.append("<ul>")
            elif depth < len(list_stack):
                _close_lists(depth)
            out.append(f"<li>{_format_inline(bullet_match.group(2).strip())}</li>")
            continue

        _close_lists(0)
        paragraph_buf.append(stripped)

    _flush_paragraph()
    _close_lists(0)
    return "\n".join(out)


def _extract_meta(md_text: str, fallback_title: str) -> tuple[str, str, int]:
    title = fallback_title
    overview = ""
    item_count = 0
    for line in md_text.splitlines():
        s = line.strip()
        if s.startswith("# ") and title == fallback_title:
            title = s[2:].strip()
        elif s.startswith("## ") and title == fallback_title:
            title = s[3:].strip()
        elif s.startswith("> ") and not overview:
            overview = s[2:].strip()
        elif s.startswith("### "):
            item_count += 1
    return title, overview, item_count


def _extract_date_str(stem: str) -> str:
    match = re.search(r"(\d{4}-\d{2}-\d{2})", stem)
    return match.group(1) if match else datetime.now(SHANGHAI_TZ).strftime("%Y-%m-%d")


def _parse_entry(path: Path, kind: ReportKind, *, is_sample: bool = False) -> ReportEntry:
    md_text = path.read_text(encoding="utf-8")
    slug = path.stem
    date_str = _extract_date_str(slug)
    fallback_title = f"TechPulse {kind.title()} · {date_str}"
    title, overview, item_count = _extract_meta(md_text, fallback_title)
    return ReportEntry(
        kind=kind,
        slug=slug,
        date_str=date_str,
        title=title,
        overview=overview,
        markdown=md_text,
        html_content=markdown_to_html(md_text),
        is_sample=is_sample,
        item_count=item_count,
    )


def load_reports(
    archive_dir: Path,
    examples_dir: Path | None = None,
    *,
    include_examples: bool = False,
) -> list[ReportEntry]:
    """Load archived Markdown reports, optionally falling back to bundled samples."""
    entries: list[ReportEntry] = []
    if archive_dir.exists():
        for md_path in sorted(archive_dir.glob("*.md"), reverse=True):
            entries.append(_parse_entry(md_path, "weekly"))
        ai_dir = archive_dir / "ai-news"
        if ai_dir.exists():
            for md_path in sorted(ai_dir.glob("*.md"), reverse=True):
                entries.append(_parse_entry(md_path, "ai-news"))

    if not entries and include_examples and examples_dir and examples_dir.exists():
        weekly_sample = examples_dir / "weekly-digest-sample.md"
        ai_sample = examples_dir / "ai-news-sample.md"
        if weekly_sample.exists():
            entries.append(_parse_entry(weekly_sample, "weekly", is_sample=True))
        if ai_sample.exists():
            entries.append(_parse_entry(ai_sample, "ai-news", is_sample=True))

    entries.sort(key=lambda e: (e.date_str, 1 if e.kind == "ai-news" else 0, e.slug), reverse=True)
    return entries


def _parse_pub_datetime(date_str: str) -> datetime:
    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
        return dt.replace(hour=9, minute=0, tzinfo=SHANGHAI_TZ).astimezone(timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


def build_rss_xml(
    reports: list[ReportEntry],
    *,
    title: str,
    description: str,
    site_url: str,
    feed_filename: str,
) -> str:
    """Generate a valid RSS 2.0 XML document for a list of reports."""
    base = site_url.strip().rstrip("/")
    rss = ET.Element(
        "rss",
        {
            "version": "2.0",
            "xmlns:atom": "http://www.w3.org/2005/Atom",
        },
    )
    channel = ET.SubElement(rss, "channel")
    ET.SubElement(channel, "title").text = title
    ET.SubElement(channel, "link").text = f"{base}/" if base else "./"
    ET.SubElement(channel, "description").text = description
    ET.SubElement(channel, "language").text = "zh-CN"
    ET.SubElement(channel, "lastBuildDate").text = format_datetime(datetime.now(timezone.utc))

    atom_href = f"{base}/{feed_filename}" if base else feed_filename
    ET.SubElement(
        channel,
        "atom:link",
        {"href": atom_href, "rel": "self", "type": "application/rss+xml"},
    )

    for entry in reports[:30]:
        item = ET.SubElement(channel, "item")
        item_link = f"{base}/{entry.rel_path}" if base else entry.rel_path
        ET.SubElement(item, "title").text = entry.title
        ET.SubElement(item, "link").text = item_link
        ET.SubElement(
            item,
            "guid",
            {"isPermaLink": "true" if base.startswith(("http://", "https://")) else "false"},
        ).text = item_link
        ET.SubElement(item, "pubDate").text = format_datetime(_parse_pub_datetime(entry.date_str))
        ET.SubElement(item, "category").text = entry.kind_label
        ET.SubElement(item, "description").text = entry.overview or entry.title

    ET.indent(rss, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(rss, encoding="unicode") + "\n"


BASE_CSS = """
:root {
  --bg: #f8fafc;
  --surface: #ffffff;
  --surface-muted: #f1f5f9;
  --text: #0f172a;
  --text-muted: #475569;
  --border: #e2e8f0;
  --accent: #2563eb;
  --accent-soft: #dbeafe;
  --badge-weekly-bg: #eff6ff;
  --badge-weekly-fg: #1d4ed8;
  --badge-ai-bg: #fef2f2;
  --badge-ai-fg: #b91c1c;
}
[data-theme="dark"] {
  --bg: #0b1120;
  --surface: #111827;
  --surface-muted: #1e293b;
  --text: #f8fafc;
  --text-muted: #94a3b8;
  --border: #1f2937;
  --accent: #60a5fa;
  --accent-soft: #1e3a8a;
  --badge-weekly-bg: #172554;
  --badge-weekly-fg: #93c5fd;
  --badge-ai-bg: #450a0a;
  --badge-ai-fg: #fca5a5;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--text);
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Hiragino Sans GB", "Microsoft YaHei", sans-serif;
  line-height: 1.68;
}
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
.container { max-width: 960px; margin: 0 auto; padding: 28px 20px 64px; }
.topbar {
  display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
  gap: 12px; padding-bottom: 18px; border-bottom: 1px solid var(--border); margin-bottom: 24px;
}
.brand { display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 20px; color: var(--text); }
.brand-dot { width: 10px; height: 10px; border-radius: 999px; background: var(--accent); display: inline-block; }
.nav-links { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; font-size: 13px; }
.btn {
  display: inline-flex; align-items: center; gap: 6px; padding: 6px 12px;
  border-radius: 8px; border: 1px solid var(--border); background: var(--surface);
  color: var(--text); font-size: 13px; font-weight: 600; cursor: pointer;
}
.btn:hover { border-color: var(--accent); text-decoration: none; }
.btn.active { background: var(--accent); color: #ffffff; border-color: var(--accent); }
.hero {
  background: var(--surface); border: 1px solid var(--border); border-radius: 16px;
  padding: 24px; margin-bottom: 20px;
}
.hero h1 { margin: 0 0 8px; font-size: 26px; line-height: 1.25; }
.hero p { margin: 0 0 16px; color: var(--text-muted); font-size: 15px; }
.lab-strip { display: flex; flex-wrap: wrap; gap: 6px; }
.lab-pill {
  font-size: 11px; font-weight: 600; padding: 3px 9px; border-radius: 999px;
  background: var(--surface-muted); color: var(--text); border: 1px solid var(--border);
}
.controls {
  display: flex; flex-wrap: wrap; gap: 10px; align-items: center; justify-content: space-between;
  margin-bottom: 18px;
}
.filter-group { display: flex; gap: 8px; flex-wrap: wrap; }
.search-input {
  min-width: 240px; flex: 1; max-width: 340px; padding: 8px 12px;
  border-radius: 8px; border: 1px solid var(--border); background: var(--surface);
  color: var(--text); font-size: 14px;
}
.card-list { display: grid; gap: 14px; }
.card {
  background: var(--surface); border: 1px solid var(--border); border-radius: 12px;
  padding: 18px 20px; transition: border-color 0.15s ease;
}
.card:hover { border-color: var(--accent); }
.card-meta { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 8px; font-size: 12px; color: var(--text-muted); }
.badge { display: inline-block; padding: 2px 8px; border-radius: 6px; font-size: 11px; font-weight: 700; }
.badge-weekly { background: var(--badge-weekly-bg); color: var(--badge-weekly-fg); }
.badge-ai { background: var(--badge-ai-bg); color: var(--badge-ai-fg); }
.badge-sample { background: var(--surface-muted); color: var(--text-muted); }
.card h2 { margin: 0 0 6px; font-size: 18px; line-height: 1.35; }
.card p { margin: 0; color: var(--text-muted); font-size: 14px; }
.article-wrap {
  background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 28px;
}
.article-wrap h1 { margin-top: 0; font-size: 26px; line-height: 1.3; }
.article-wrap h2 { margin-top: 28px; padding-bottom: 6px; border-bottom: 1px solid var(--border); font-size: 20px; }
.article-wrap h3 { margin-top: 20px; font-size: 16.5px; }
.article-wrap blockquote {
  margin: 14px 0; padding: 10px 14px; border-left: 4px solid var(--accent);
  background: var(--surface-muted); border-radius: 0 8px 8px 0; color: var(--text-muted);
}
.article-wrap blockquote p { margin: 0; }
.article-wrap code {
  padding: 2px 6px; border-radius: 5px; background: var(--surface-muted);
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace; font-size: 0.9em;
}
.article-wrap ul { padding-left: 20px; }
.article-wrap li { margin-bottom: 6px; }
.article-wrap hr { border: 0; border-top: 1px solid var(--border); margin: 24px 0; }
.footer { margin-top: 36px; padding-top: 18px; border-top: 1px solid var(--border); font-size: 13px; color: var(--text-muted); display: flex; flex-wrap: wrap; justify-content: space-between; gap: 10px; }
"""

INDEX_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>TechPulse · Weekly Tech Digest &amp; 10-Lab AI Radar</title>
  <link rel="alternate" type="application/rss+xml" title="TechPulse All Feeds" href="feed.xml" />
  <link rel="alternate" type="application/rss+xml" title="TechPulse Weekly Digest" href="weekly.xml" />
  <link rel="alternate" type="application/rss+xml" title="TechPulse AI Lab Alerts" href="ai-news.xml" />
  <style>{{ css }}</style>
</head>
<body>
  <div class="container">
    <header class="topbar">
      <a class="brand" href="index.html"><span class="brand-dot"></span>TechPulse</a>
      <nav class="nav-links">
        <a class="btn" href="feed.xml">RSS All</a>
        <a class="btn" href="weekly.xml">RSS Weekly</a>
        <a class="btn" href="ai-news.xml">RSS AI Alerts</a>
        <a class="btn" href="{{ repo_url }}" target="_blank" rel="noopener noreferrer">GitHub ↗</a>
        <button class="btn" id="theme-toggle" type="button">Theme</button>
      </nav>
    </header>

    <section class="hero">
      <h1>Weekly Tech Digest &amp; 10-Lab AI Radar</h1>
      <p>Automated intelligence across GitHub, YouTube, Bilibili, and 10 Global &amp; China AI Labs — rendered into clean digests, RSS feeds, emails, and webhooks.</p>
      <div class="lab-strip">
        {% for lab in labs %}
        <span class="lab-pill"><span style="color:{{ lab.color }};">●</span> {{ lab.name }} ({{ lab.region }})</span>
        {% endfor %}
      </div>
    </section>

    <div class="controls">
      <div class="filter-group">
        <button class="btn active" type="button" data-filter="all">All ({{ reports | length }})</button>
        <button class="btn" type="button" data-filter="weekly">Weekly ({{ weekly_count }})</button>
        <button class="btn" type="button" data-filter="ai-news">AI Alerts ({{ ai_count }})</button>
      </div>
      <input class="search-input" id="search-box" type="search" placeholder="Search reports, models, repos..." />
    </div>

    <main class="card-list" id="report-list">
      {% for entry in reports %}
      <article class="card" data-kind="{{ entry.kind }}" data-search="{{ (entry.title + ' ' + entry.overview + ' ' + entry.date_str) | lower }}">
        <div class="card-meta">
          <span class="badge {{ 'badge-weekly' if entry.kind == 'weekly' else 'badge-ai' }}">{{ entry.kind_label }}</span>
          {% if entry.is_sample %}<span class="badge badge-sample">Sample Preview</span>{% endif %}
          <span>{{ entry.date_str }}</span>
          {% if entry.item_count %}<span>· {{ entry.item_count }} sections/items</span>{% endif %}
        </div>
        <h2><a href="{{ entry.rel_path }}">{{ entry.title }}</a></h2>
        <p>{{ entry.overview or 'Open report to read full breakdown and source links.' }}</p>
      </article>
      {% endfor %}
    </main>

    <footer class="footer">
      <span>Generated by <a href="{{ repo_url }}" target="_blank" rel="noopener noreferrer">TechPulse</a> · AGPL-3.0-only</span>
      <span>Feeds: <a href="feed.xml">feed.xml</a> · <a href="weekly.xml">weekly.xml</a> · <a href="ai-news.xml">ai-news.xml</a></span>
    </footer>
  </div>

  <script>
    (function() {
      const root = document.documentElement;
      const saved = localStorage.getItem('tp-theme');
      if (saved === 'dark') root.setAttribute('data-theme', 'dark');
      document.getElementById('theme-toggle').addEventListener('click', function() {
        const next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
        if (next === 'dark') root.setAttribute('data-theme', 'dark');
        else root.removeAttribute('data-theme');
        localStorage.setItem('tp-theme', next);
      });

      let currentKind = 'all';
      const searchBox = document.getElementById('search-box');
      const cards = Array.from(document.querySelectorAll('#report-list .card'));
      const filterBtns = Array.from(document.querySelectorAll('[data-filter]'));

      function applyFilter() {
        const q = (searchBox.value || '').trim().toLowerCase();
        cards.forEach(function(card) {
          const matchKind = currentKind === 'all' || card.dataset.kind === currentKind;
          const matchText = !q || (card.dataset.search || '').includes(q);
          card.style.display = (matchKind && matchText) ? '' : 'none';
        });
      }

      filterBtns.forEach(function(btn) {
        btn.addEventListener('click', function() {
          currentKind = btn.dataset.filter;
          filterBtns.forEach(function(b) { b.classList.toggle('active', b === btn); });
          applyFilter();
        });
      });
      searchBox.addEventListener('input', applyFilter);
    })();
  </script>
</body>
</html>
"""

REPORT_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{{ entry.title }} · TechPulse</title>
  <link rel="alternate" type="application/rss+xml" title="TechPulse All Feeds" href="../feed.xml" />
  <style>{{ css }}</style>
</head>
<body>
  <div class="container">
    <header class="topbar">
      <a class="brand" href="../index.html"><span class="brand-dot"></span>TechPulse</a>
      <nav class="nav-links">
        <a class="btn" href="../index.html">← All Reports</a>
        <a class="btn" href="../feed.xml">RSS</a>
        <a class="btn" href="{{ repo_url }}" target="_blank" rel="noopener noreferrer">GitHub ↗</a>
        <button class="btn" id="theme-toggle" type="button">Theme</button>
      </nav>
    </header>

    <article class="article-wrap">
      <div class="card-meta" style="margin-bottom:14px;">
        <span class="badge {{ 'badge-weekly' if entry.kind == 'weekly' else 'badge-ai' }}">{{ entry.kind_label }}</span>
        {% if entry.is_sample %}<span class="badge badge-sample">Sample Preview</span>{% endif %}
        <span>{{ entry.date_str }}</span>
      </div>
      {{ entry.html_content | safe }}
    </article>

    <footer class="footer">
      <span><a href="../index.html">← Back to TechPulse Archive</a></span>
      <span>Generated by <a href="{{ repo_url }}" target="_blank" rel="noopener noreferrer">TechPulse</a> · AGPL-3.0-only</span>
    </footer>
  </div>
  <script>
    (function() {
      const root = document.documentElement;
      if (localStorage.getItem('tp-theme') === 'dark') root.setAttribute('data-theme', 'dark');
      document.getElementById('theme-toggle').addEventListener('click', function() {
        const next = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
        if (next === 'dark') root.setAttribute('data-theme', 'dark');
        else root.removeAttribute('data-theme');
        localStorage.setItem('tp-theme', next);
      });
    })();
  </script>
</body>
</html>
"""


def build_site(
    archive_dir: Path,
    output_dir: Path,
    *,
    base_url: str = "",
    examples_dir: Path | None = None,
    include_examples: bool = False,
    repo_url: str = "https://github.com/UnC1ear/TechPulse",
) -> dict[str, int]:
    """Render static archive HTML pages and RSS 2.0 feeds into output_dir."""
    reports = load_reports(archive_dir, examples_dir=examples_dir, include_examples=include_examples)
    weekly_reports = [r for r in reports if r.kind == "weekly"]
    ai_reports = [r for r in reports if r.kind == "ai-news"]

    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "weekly").mkdir(parents=True, exist_ok=True)
    (output_dir / "ai-news").mkdir(parents=True, exist_ok=True)
    (output_dir / ".nojekyll").write_text("", encoding="utf-8")

    env = Environment(loader=BaseLoader(), autoescape=True)
    index_tmpl = env.from_string(INDEX_TEMPLATE)
    report_tmpl = env.from_string(REPORT_TEMPLATE)

    (output_dir / "index.html").write_text(
        index_tmpl.render(
            css=BASE_CSS,
            reports=reports,
            weekly_count=len(weekly_reports),
            ai_count=len(ai_reports),
            labs=TRACKED_LABS,
            repo_url=repo_url,
        ),
        encoding="utf-8",
    )

    for entry in reports:
        target = output_dir / entry.rel_path
        target.write_text(
            report_tmpl.render(css=BASE_CSS, entry=entry, repo_url=repo_url),
            encoding="utf-8",
        )

    (output_dir / "feed.xml").write_text(
        build_rss_xml(
            reports,
            title="TechPulse · All Digests & AI Alerts",
            description="Weekly Tech Digest and 10-Lab AI Real-Time News Monitor",
            site_url=base_url,
            feed_filename="feed.xml",
        ),
        encoding="utf-8",
    )
    (output_dir / "weekly.xml").write_text(
        build_rss_xml(
            weekly_reports,
            title="TechPulse · Weekly Tech Digest",
            description="Weekly synthesis across GitHub, YouTube, and Bilibili",
            site_url=base_url,
            feed_filename="weekly.xml",
        ),
        encoding="utf-8",
    )
    (output_dir / "ai-news.xml").write_text(
        build_rss_xml(
            ai_reports,
            title="TechPulse · AI Lab Real-Time Alerts",
            description="Real-time updates across 10 Global and China AI Labs",
            site_url=base_url,
            feed_filename="ai-news.xml",
        ),
        encoding="utf-8",
    )

    return {
        "total": len(reports),
        "weekly": len(weekly_reports),
        "ai_news": len(ai_reports),
        "sample": sum(1 for r in reports if r.is_sample),
    }
