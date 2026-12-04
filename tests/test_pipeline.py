from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from src.config import load_config
from src.fetchers.bilibili import get_mixin_key, sign_wbi_params
from src.fetchers.github import parse_trending_html
from src.fetchers.youtube import parse_youtube_feed
from src.models import RawItem, SourceStatus
from src.renderer import render_digest
from src.state import SeenStore
from src.summarizer import build_fallback_digest


SAMPLE_TRENDING_HTML = """
<html><body>
<article class="Box-row">
  <h2><a href="/astral-sh/uv">astral-sh / uv</a></h2>
  <p>An extremely fast Python package and project manager, written in Rust.</p>
  <span itemprop="programmingLanguage">Rust</span>
  <a href="/astral-sh/uv/stargazers">45,123</a>
  <span class="d-inline-block float-sm-right">2,340 stars this week</span>
</article>
</body></html>
"""

SAMPLE_YOUTUBE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns:yt="http://www.youtube.com/xml/schemas/2015"
      xmlns:media="http://search.yahoo.com/mrss/"
      xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <yt:videoId>dQw4w9WgXcQ</yt:videoId>
    <title>New AI Agent Framework in 100 Seconds</title>
    <link rel="alternate" href="https://www.youtube.com/watch?v=dQw4w9WgXcQ"/>
    <published>{published}</published>
    <media:group>
      <media:description>A quick breakdown of the latest agent runtime.</media:description>
      <media:community>
        <media:statistics views="120500"/>
      </media:community>
    </media:group>
  </entry>
</feed>
"""


class WeeklyDigestTests(unittest.TestCase):
    def test_load_config(self) -> None:
        cfg = load_config()
        self.assertEqual(cfg.llm.get("default_model"), "gemini-3.8-flash")
        self.assertTrue(len(cfg.youtube.get("channels", [])) >= 3)
        self.assertTrue(len(cfg.bilibili.get("ups", [])) >= 3)

    def test_seen_store_dedup_and_prune(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store_path = Path(tmp) / "seen.json"
            store = SeenStore(store_path, retention_days=30)
            now = datetime.now(timezone.utc)
            old = now - timedelta(days=60)
            store.mark_seen(["old:1"], now=old)
            store.mark_seen(["new:1"], now=now)
            store.save()

            reloaded = SeenStore(store_path, retention_days=30)
            self.assertFalse(reloaded.is_seen("old:1"))
            self.assertTrue(reloaded.is_seen("new:1"))

            items = [
                RawItem(id="new:1", platform="github", title="dup", url="https://a", author="a"),
                RawItem(id="fresh:2", platform="github", title="fresh", url="https://b", author="b"),
                RawItem(id="fresh:2", platform="github", title="fresh-dup", url="https://b", author="b"),
            ]
            filtered = reloaded.filter_unseen(items)
            self.assertEqual([i.id for i in filtered], ["fresh:2"])

    def test_parse_github_trending(self) -> None:
        items = parse_trending_html(SAMPLE_TRENDING_HTML, "rust", max_items=5)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].id, "github:repo:astral-sh/uv")
        self.assertEqual(items[0].metrics["stars"], 45123)
        self.assertEqual(items[0].metrics["stars_this_week"], 2340)

    def test_parse_youtube_feed(self) -> None:
        now = datetime.now(timezone.utc)
        xml = SAMPLE_YOUTUBE_XML.format(published=now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        items = parse_youtube_feed(xml, "Fireship", "AI", now - timedelta(days=7), max_videos=5)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].id, "youtube:dQw4w9WgXcQ")
        self.assertIn("Agent", items[0].title)

    def test_bilibili_wbi_signing(self) -> None:
        img_key = "7cd084941338484aae1ad9425b84077c"
        sub_key = "4932caff0ff746eab6f01bf08b70ac45"
        mixin = get_mixin_key(img_key + sub_key)
        self.assertEqual(len(mixin), 32)
        signed = sign_wbi_params({"mid": 1567748478, "ps": 10}, img_key, sub_key)
        self.assertIn("wts", signed)
        self.assertIn("w_rid", signed)
        self.assertEqual(len(signed["w_rid"]), 32)

    def test_fallback_digest_and_rendering(self) -> None:
        items = [
            RawItem(
                id="github:repo:a/b",
                platform="github",
                title="a/b",
                url="https://github.com/a/b",
                author="a",
                summary="High performance engine",
            ),
            RawItem(
                id="youtube:xyz",
                platform="youtube",
                title="Deep Dive into Rust Async",
                url="https://www.youtube.com/watch?v=xyz",
                author="Fireship",
                summary="Explains async internals",
            ),
            RawItem(
                id="bilibili:BV1xx",
                platform="bilibili",
                title="大模型推理加速实战",
                url="https://www.bilibili.com/video/BV1xx",
                author="跟李沐学AI",
                summary="KV Cache 优化详解",
            ),
        ]
        digest = build_fallback_digest(items, "unit-test")
        statuses = [
            SourceStatus(platform="github", status="ok", fetched_count=1, kept_count=1),
            SourceStatus(platform="youtube", status="ok", fetched_count=1, kept_count=1),
            SourceStatus(platform="bilibili", status="degraded", fetched_count=1, kept_count=1, errors=["已降级 RSSHub"]),
        ]
        html, md, txt = render_digest(
            digest=digest,
            statuses=statuses,
            title="每周技术前沿周报",
            model_used="gemini-flash-latest",
            llm_warnings=[],
            now=datetime.now(timezone.utc),
        )
        self.assertIn("本周 Top 3 必看", html)
        self.assertIn("数据源运行状态与告警", html)
        self.assertIn("已降级 RSSHub", html)
        self.assertIn("https://github.com/a/b", md)
        self.assertTrue(len(txt) > 100)

    def test_safe_int_bilibili_and_runner_label(self) -> None:
        from src.fetchers.bilibili import _parse_bili_video_item
        from src.utils import safe_int

        self.assertEqual(safe_int("--"), 0)
        self.assertEqual(safe_int(None, 7), 7)
        now = datetime.now(timezone.utc)
        item = _parse_bili_video_item(
            {"bvid": "BV1abc", "title": "测试", "pubdate": None, "stat": {"view": "--", "like": "12"}, "owner": {"name": "UP", "mid": "42"}},
            now=now,
            cutoff=now - timedelta(days=7),
            default_author="B站科技区",
        )
        self.assertIsNotNone(item)
        assert item is not None
        self.assertEqual(item.metrics["views"], 0)
        self.assertEqual(item.metrics["likes"], 12)

        extra_items = [
            RawItem(id=f"x:{i}", platform="github", title=f"t{i}", url="https://x", author="a")
            for i in range(4)
        ]
        digest = build_fallback_digest(extra_items, "test")
        self.assertEqual(len(digest.top_picks), 3)
        self.assertTrue(any(sec.topic == "GitHub 开源项目" for sec in digest.sections))
        html, _, _ = render_digest(
            digest=digest,
            statuses=[],
            title="每周技术前沿周报",
            model_used="mock",
            llm_warnings=[],
            now=now,
            runner_label="self-hosted",
        )
        self.assertIn("由 self-hosted 自动构建", html)


if __name__ == "__main__":
    unittest.main()
