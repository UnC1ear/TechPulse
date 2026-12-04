from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import httpx

from src.ai_monitor import build_fallback_ai_batch, run_ai_monitor_once
from src.ai_monitor_renderer import build_alert_subject, render_ai_alert
from src.config import RuntimeConfig, load_config
from src.fetchers.ai_official import (
    canonicalize_url,
    parse_official_html,
    parse_official_rss,
)
from src.fetchers.ai_releases import (
    is_quantized_or_derived_model,
    parse_github_org_repos,
    parse_huggingface_models,
)
from src.fetchers.x_feed import extract_tweet_id, fetch_x_account, parse_x_rss
from src.models import AINewsItem, MonitorSourceStatus

SAMPLE_OFFICIAL_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>OpenAI News</title>
    <item>
      <title>Introducing GPT-5.5</title>
      <link>https://openai.com/index/introducing-gpt-5-5/?utm_source=rss</link>
      <pubDate>{pub_date}</pubDate>
      <description><![CDATA[<p>A major leap in reasoning and coding performance.</p>]]></description>
    </item>
    <item>
      <title>Old Announcement</title>
      <link>https://openai.com/index/old-post/</link>
      <pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate>
      <description>Old news that should be filtered out.</description>
    </item>
  </channel>
</rss>
"""

SAMPLE_OFFICIAL_HTML = """
<html><body>
  <nav><a href="/news/">News</a></nav>
  <main>
    <article>
      <a href="/news/claude-4-5-sonnet">
        <h3>Introducing Claude 4.5 Sonnet</h3>
        <p>Next-generation coding and agentic model from Anthropic.</p>
      </a>
    </article>
    <article>
      <a href="/news/claude-4-5-sonnet?ref=home">Read more</a>
    </article>
  </main>
</body></html>
"""

SAMPLE_X_RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Anthropic / @AnthropicAI</title>
    <item>
      <title>Today we are launching Claude Code 2.0 with faster multi-file edits.</title>
      <link>https://xcancel.com/AnthropicAI/status/1899999999999999999#m</link>
      <pubDate>{pub_date}</pubDate>
      <description><![CDATA[<p>Today we are launching Claude Code 2.0 with faster multi-file edits.</p>]]></description>
    </item>
    <item>
      <title>R to @someone: Thanks for the feedback!</title>
      <link>https://xcancel.com/AnthropicAI/status/1899999999999999998#m</link>
      <pubDate>{pub_date}</pubDate>
      <description>Thanks for the feedback!</description>
    </item>
    <item>
      <title>RT by @AnthropicAI: Some retweeted post</title>
      <link>https://xcancel.com/AnthropicAI/status/1899999999999999997#m</link>
      <pubDate>{pub_date}</pubDate>
      <description>Some retweeted post</description>
    </item>
  </channel>
</rss>
"""


class AIMonitorTests(unittest.TestCase):
    def test_config_contains_ten_labs(self) -> None:
        cfg = load_config()
        labs = cfg.ai_monitor.get("labs", [])
        lab_ids = {lab["id"] for lab in labs}
        self.assertEqual(
            lab_ids,
            {
                "claude",
                "gemini",
                "openai",
                "grok",
                "deepseek",
                "qwen",
                "kimi",
                "zhipu",
                "bytedance_seed",
                "minimax",
            },
        )
        cn_labs = [lab for lab in labs if lab.get("region") == "cn"]
        self.assertEqual(len(cn_labs), 6)
        for lab in cn_labs:
            self.assertTrue(len(lab.get("official_sites", [])) >= 1)
            self.assertTrue(len(lab.get("x_accounts", [])) >= 1)
            self.assertTrue(len(lab.get("github_orgs", [])) >= 1)
            self.assertTrue(len(lab.get("huggingface_orgs", [])) >= 1)

    def test_huggingface_quantization_filter_and_parsing(self) -> None:
        self.assertTrue(is_quantized_or_derived_model("Qwen/Qwen3-32B-GGUF"))
        self.assertTrue(is_quantized_or_derived_model("deepseek-ai/DeepSeek-V4-FP8"))
        self.assertTrue(is_quantized_or_derived_model("Qwen/Qwen3-7B-Instruct-AWQ"))
        self.assertFalse(is_quantized_or_derived_model("Qwen/Qwen3-32B-Instruct"))
        self.assertFalse(is_quantized_or_derived_model("deepseek-ai/DeepSeek-R2"))

        now = datetime.now(timezone.utc)
        raw_models = [
            {
                "id": "Qwen/Qwen3-32B-GGUF",
                "createdAt": now.isoformat(),
                "pipeline_tag": "text-generation",
            },
            {
                "id": "Qwen/Qwen3-32B-Instruct",
                "createdAt": now.isoformat(),
                "pipeline_tag": "text-generation",
                "library_name": "transformers",
                "tags": ["transformers", "qwen3", "license:apache-2.0"],
            },
            {
                "id": "Qwen/Qwen2-7B",
                "createdAt": "2024-06-01T00:00:00.000Z",
            },
        ]
        items = parse_huggingface_models(
            raw_models=raw_models,
            org="Qwen",
            lab_id="qwen",
            lab_name="Qwen (阿里通义)",
            lab_color="#6366f1",
            region="cn",
            cutoff=now - timedelta(hours=48),
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].id, "ai_hf:qwen/qwen3-32b-instruct")
        self.assertEqual(items[0].channel, "huggingface")
        self.assertEqual(items[0].region, "cn")

    def test_parse_github_org_repos(self) -> None:
        now = datetime.now(timezone.utc)
        raw_repos = [
            {
                "full_name": "deepseek-ai/DeepSeek-R2",
                "html_url": "https://github.com/deepseek-ai/DeepSeek-R2",
                "description": "Next-gen open reasoning model",
                "created_at": now.isoformat(),
                "fork": False,
                "archived": False,
                "language": "Python",
                "stargazers_count": 3200,
                "topics": ["llm", "reasoning"],
            },
            {
                "full_name": "deepseek-ai/some-fork",
                "html_url": "https://github.com/deepseek-ai/some-fork",
                "created_at": now.isoformat(),
                "fork": True,
            },
        ]
        items = parse_github_org_repos(
            raw_repos=raw_repos,
            org="deepseek-ai",
            lab_id="deepseek",
            lab_name="DeepSeek",
            lab_color="#4d6bfe",
            region="cn",
            cutoff=now - timedelta(hours=48),
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].id, "ai_gh_repo:deepseek-ai/deepseek-r2")
        self.assertEqual(items[0].channel, "github")
        self.assertEqual(items[0].region, "cn")

    def test_canonicalize_url_strips_tracking_and_slash(self) -> None:
        self.assertEqual(
            canonicalize_url("https://OpenAI.com/index/test/?utm_source=x&ref=1#top"),
            "https://openai.com/index/test",
        )

    def test_parse_official_rss(self) -> None:
        now = datetime.now(timezone.utc)
        pub_date = now.strftime("%a, %d %b %Y %H:%M:%S GMT")
        xml = SAMPLE_OFFICIAL_RSS.format(pub_date=pub_date)
        items = parse_official_rss(
            xml_text=xml,
            lab_id="openai",
            lab_name="OpenAI",
            lab_color="#10a37f",
            source_name="OpenAI News",
            cutoff=now - timedelta(hours=48),
            max_items=5,
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].title, "Introducing GPT-5.5")
        self.assertEqual(items[0].url, "https://openai.com/index/introducing-gpt-5-5")
        self.assertIn("reasoning", items[0].content)

    def test_parse_official_html_fallback(self) -> None:
        items = parse_official_html(
            html_text=SAMPLE_OFFICIAL_HTML,
            base_url="https://www.anthropic.com/news",
            link_prefix="/news/",
            lab_id="claude",
            lab_name="Claude (Anthropic)",
            lab_color="#d97757",
            source_name="Anthropic News",
            max_items=5,
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].title, "Introducing Claude 4.5 Sonnet")
        self.assertEqual(items[0].url, "https://www.anthropic.com/news/claude-4-5-sonnet")

    def test_parse_x_rss_filters_replies_and_retweets(self) -> None:
        now = datetime.now(timezone.utc)
        pub_date = now.strftime("%a, %d %b %Y %H:%M:%S GMT")
        xml = SAMPLE_X_RSS.format(pub_date=pub_date)

        self.assertEqual(
            extract_tweet_id("https://xcancel.com/AnthropicAI/status/1899999999999999999#m"),
            "1899999999999999999",
        )
        items = parse_x_rss(
            xml_text=xml,
            handle="AnthropicAI",
            lab_id="claude",
            lab_name="Claude (Anthropic)",
            lab_color="#d97757",
            cutoff=now - timedelta(hours=48),
            max_items=5,
            include_replies=False,
            include_retweets=False,
        )
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].id, "ai_x:anthropicai:1899999999999999999")
        self.assertEqual(items[0].url, "https://x.com/AnthropicAI/status/1899999999999999999")

    def test_render_ai_alert_html_and_subject(self) -> None:
        now = datetime.now(timezone.utc)
        items = [
            AINewsItem(
                id="ai_web:openai:https://openai.com/index/gpt-5-5",
                lab_id="openai",
                lab_name="OpenAI",
                lab_color="#10a37f",
                channel="official_web",
                source_name="OpenAI News",
                title="Introducing GPT-5.5",
                url="https://openai.com/index/gpt-5-5",
                published_at=now,
                content="Major reasoning upgrade.",
            ),
            AINewsItem(
                id="ai_x:grok:1234567890",
                lab_id="grok",
                lab_name="Grok (xAI)",
                lab_color="#111827",
                channel="x",
                source_name="@grok",
                title="@grok: Grok 4 is live for everyone!",
                url="https://x.com/grok/status/1234567890",
                published_at=now,
                content="Grok 4 is live for everyone!",
            ),
        ]
        batch = build_fallback_ai_batch(items, "unit-test")
        statuses = [
            MonitorSourceStatus(lab_name="OpenAI", channel="official_web", source_name="OpenAI News", status="ok", fetched_count=1, via="rss"),
            MonitorSourceStatus(lab_name="Grok (xAI)", channel="x", source_name="@grok", status="ok", fetched_count=1, via="nitter"),
        ]
        subject, html, md, txt = render_ai_alert(
            items=items,
            batch=batch,
            statuses=statuses,
            title="AI 大厂实时资讯快讯",
            model_used="mock",
            llm_warnings=[],
            now=now,
        )
        self.assertIn("OpenAI / Grok", subject)
        self.assertIn("2 条新资讯", subject)
        self.assertIn("Introducing GPT-5.5", html)
        self.assertIn("https://x.com/grok/status/1234567890", md)
        self.assertTrue(len(txt) > 80)

        single_subject = build_alert_subject([items[0]], {b.id: b for b in batch.items})
        self.assertIn("OpenAI", single_subject)
        self.assertIn("Introducing GPT-5.5", single_subject)

    def test_bootstrap_silent_then_immediate_email_on_new_item(self) -> None:
        now = datetime.now(timezone.utc)
        initial_item = AINewsItem(
            id="ai_web:claude:https://www.anthropic.com/news/post-1",
            lab_id="claude",
            lab_name="Claude (Anthropic)",
            lab_color="#d97757",
            channel="official_web",
            source_name="Anthropic News",
            title="Existing Post",
            url="https://www.anthropic.com/news/post-1",
            published_at=now,
            content="Old baseline content.",
        )
        fresh_item = AINewsItem(
            id="ai_x:OpenAI:999888777",
            lab_id="openai",
            lab_name="OpenAI",
            lab_color="#10a37f",
            channel="x",
            source_name="@OpenAI",
            title="@OpenAI: Brand new model released!",
            url="https://x.com/OpenAI/status/999888777",
            published_at=now,
            content="Brand new model released!",
        )

        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "ai_news_seen.json"
            archive_dir = Path(tmp) / "archive"
            with patch("src.ai_monitor.collect_ai_news", return_value=([initial_item], [])), \
                 patch("src.ai_monitor.send_email") as mock_send:
                # 1st run: silent bootstrap -> records baseline, does NOT send email
                rc1 = run_ai_monitor_once(mock_llm=True, state_path=state_path, archive_dir=archive_dir)
                self.assertEqual(rc1, 0)
                mock_send.assert_not_called()
                self.assertTrue(state_path.exists())

            with patch("src.ai_monitor.collect_ai_news", return_value=([initial_item, fresh_item], [])), \
                 patch("src.ai_monitor.send_email") as mock_send:
                # 2nd run: fresh item detected -> immediately sends email for ONLY the fresh item
                rc2 = run_ai_monitor_once(mock_llm=True, state_path=state_path, archive_dir=archive_dir)
                self.assertEqual(rc2, 0)
                mock_send.assert_called_once()
                call_kwargs = mock_send.call_args.kwargs
                self.assertIn("OpenAI", call_kwargs["subject"])
                self.assertIn("Brand new model released!", call_kwargs["html_body"])
                self.assertNotIn("Existing Post", call_kwargs["html_body"])

            with patch("src.ai_monitor.collect_ai_news", return_value=([initial_item, fresh_item], [])), \
                 patch("src.ai_monitor.send_email") as mock_send:
                # 3rd run: no new items -> does NOT send email
                rc3 = run_ai_monitor_once(mock_llm=True, state_path=state_path, archive_dir=archive_dir)
                self.assertEqual(rc3, 0)
                mock_send.assert_not_called()

    def test_rsshub_url_and_mirror_ordering(self) -> None:
        cfg = RuntimeConfig(
            raw={},
            gemini_api_key="",
            gemini_model="gemini-3.8-flash",
            smtp_from="",
            smtp_password="",
            to_emails=[],
            github_token="",
            bilibili_cookie="",
            rsshub_base_url="https://rsshub.example.com/",
            rsshub_access_key="sec+ret/123",
        )
        mirrors = cfg.ordered_rsshub_mirrors(
            ["https://rsshub.example.com", "https://rsshub.app/", "https://rsshub.app"]
        )
        self.assertEqual(mirrors, ["https://rsshub.example.com", "https://rsshub.app"])

        # Self-hosted RSSHub receives URL-encoded ?key=...
        self_url = cfg.build_rsshub_url("https://rsshub.example.com/", "/twitter/user/thsottiaux")
        self.assertEqual(
            self_url,
            "https://rsshub.example.com/twitter/user/thsottiaux?key=sec%2Bret%2F123",
        )
        self_url_with_query = cfg.build_rsshub_url(
            "https://rsshub.example.com", "bilibili/user/video/123?limit=5"
        )
        self.assertEqual(
            self_url_with_query,
            "https://rsshub.example.com/bilibili/user/video/123?limit=5&key=sec%2Bret%2F123",
        )

        # Public third-party mirrors NEVER receive rsshub_access_key
        public_url = cfg.build_rsshub_url("https://rsshub.app", "/twitter/user/thsottiaux")
        self.assertEqual(public_url, "https://rsshub.app/twitter/user/thsottiaux")
        self.assertNotIn("key=", public_url)

    def test_fetch_x_prefers_self_hosted_rsshub_and_redacts_key(self) -> None:
        now = datetime.now(timezone.utc)
        pub_date = now.strftime("%a, %d %b %Y %H:%M:%S GMT")
        xml = SAMPLE_X_RSS.format(pub_date=pub_date)
        secret_key = "super_secret_rsshub_key"

        cfg = RuntimeConfig(
            raw={
                "ai_monitor": {
                    "x": {
                        "enabled": True,
                        "nitter_instances": ["https://nitter.private.example"],
                        "rsshub_mirrors": ["https://rsshub.app"],
                    }
                }
            },
            gemini_api_key="",
            gemini_model="gemini-3.8-flash",
            smtp_from="",
            smtp_password="",
            to_emails=[],
            github_token="",
            bilibili_cookie="",
            rsshub_base_url="https://rsshub.example.com",
            rsshub_access_key=secret_key,
        )
        lab = {"id": "claude", "name": "Claude (Anthropic)", "color": "#d97757", "region": "global"}

        called_urls: list[str] = []

        def fake_get_ok(client_self, url, **kwargs):
            called_urls.append(url)
            req = httpx.Request("GET", url)
            return httpx.Response(200, text=xml, request=req)

        with httpx.Client() as client, patch.object(httpx.Client, "get", new=fake_get_ok):
            items, status = fetch_x_account(
                client=client,
                cfg=cfg,
                lab=lab,
                handle="AnthropicAI",
                cutoff=now - timedelta(hours=48),
            )

        self.assertEqual(len(called_urls), 1)
        self.assertEqual(
            called_urls[0],
            f"https://rsshub.example.com/twitter/user/AnthropicAI?key={secret_key}",
        )
        self.assertEqual(status.status, "ok")
        self.assertEqual(status.via, "rsshub_self")
        self.assertEqual(len(items), 1)

        # Error path must redact rsshub_access_key from logs
        def fake_get_err(client_self, url, **kwargs):
            req = httpx.Request("GET", url)
            raise httpx.HTTPStatusError(
                f"502 Bad Gateway for url '{url}'",
                request=req,
                response=httpx.Response(502, request=req),
            )

        with httpx.Client() as client, patch.object(httpx.Client, "get", new=fake_get_err), self.assertLogs(
            "src.fetchers.x_feed", level="DEBUG"
        ) as logs:
            items_err, status_err = fetch_x_account(
                client=client,
                cfg=cfg,
                lab=lab,
                handle="AnthropicAI",
                cutoff=now - timedelta(hours=48),
            )

        self.assertEqual(items_err, [])
        self.assertEqual(status_err.status, "failed")
        joined_logs = "\n".join(logs.output)
        self.assertNotIn(secret_key, joined_logs)
        self.assertIn("***", joined_logs)

    def test_fetch_x_circuit_breaks_http_451_and_429(self) -> None:
        now = datetime.now(timezone.utc)
        cfg = RuntimeConfig(
            raw={
                "ai_monitor": {
                    "x": {
                        "enabled": True,
                        "nitter_instances": ["https://dead.xcancel.example"],
                        "rsshub_mirrors": [],
                    }
                }
            },
            gemini_api_key="",
            gemini_model="gemini-3.8-flash",
            smtp_from="",
            smtp_password="",
            to_emails=[],
            github_token="",
            bilibili_cookie="",
        )
        lab = {"id": "openai", "name": "OpenAI", "color": "#10a37f", "region": "global"}

        # HTTP 451 / 429 must circuit-break after 3 failures
        for code in (451, 429):
            dead_mirrors: dict[str, int] = {}
            hits: list[str] = []

            def make_get(status_code: int):
                def _get(client_self, url, **kwargs):
                    hits.append(url)
                    req = httpx.Request("GET", url)
                    return httpx.Response(status_code, request=req)

                return _get

            with httpx.Client() as client, patch.object(httpx.Client, "get", new=make_get(code)):
                for i in range(4):
                    fetch_x_account(
                        client=client,
                        cfg=cfg,
                        lab=lab,
                        handle=f"user{i}",
                        cutoff=now - timedelta(hours=48),
                        dead_mirrors=dead_mirrors,
                    )

            self.assertEqual(len(hits), 3)
            self.assertEqual(dead_mirrors["https://dead.xcancel.example"], 3)

        # HTTP 404 must NOT trigger circuit-breaking
        dead_mirrors_404: dict[str, int] = {}
        hits_404: list[str] = []

        def fake_get_404(client_self, url, **kwargs):
            hits_404.append(url)
            req = httpx.Request("GET", url)
            return httpx.Response(404, request=req)

        with httpx.Client() as client, patch.object(httpx.Client, "get", new=fake_get_404):
            for i in range(4):
                fetch_x_account(
                    client=client,
                    cfg=cfg,
                    lab=lab,
                    handle=f"user{i}",
                    cutoff=now - timedelta(hours=48),
                    dead_mirrors=dead_mirrors_404,
                )

        self.assertEqual(len(hits_404), 4)
        self.assertEqual(dead_mirrors_404, {})

    def test_github_org_release_error_does_not_drop_new_repos(self) -> None:
        from src.fetchers.ai_releases import fetch_github_org_updates

        now = datetime.now(timezone.utc)
        cfg = RuntimeConfig(
            raw={"ai_monitor": {"github": {"enabled": True, "max_items_per_org": 6, "check_releases_top_repos": 2}}},
            gemini_api_key="",
            gemini_model="gemini-3.8-flash",
            smtp_from="",
            smtp_password="",
            to_emails=[],
            github_token="",
            bilibili_cookie="",
        )
        lab = {"id": "qwen", "name": "Qwen", "color": "#6366f1", "region": "cn"}

        def handle(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/orgs/QwenLM/repos" and request.url.params.get("sort") == "created":
                return httpx.Response(200, json=[{
                    "full_name": "QwenLM/new-repo",
                    "html_url": "https://github.com/QwenLM/new-repo",
                    "created_at": now.isoformat(),
                    "fork": False,
                    "archived": False,
                    "private": False,
                    "description": "new model",
                    "language": "Python",
                    "stargazers_count": 10,
                    "topics": ["llm"],
                }])
            if request.url.path == "/orgs/QwenLM/repos" and request.url.params.get("sort") == "pushed":
                return httpx.Response(200, json=[{"full_name": "QwenLM/broken-rel", "fork": False, "archived": False}])
            if request.url.path == "/repos/QwenLM/broken-rel/releases/latest":
                return httpx.Response(200, content=b"{invalid json")
            return httpx.Response(404)

        with httpx.Client(transport=httpx.MockTransport(handle)) as client:
            items, status = fetch_github_org_updates(client, cfg, lab, "QwenLM", now - timedelta(hours=24))
        self.assertEqual(status.status, "ok")
        self.assertEqual([it.id for it in items], ["ai_gh_repo:qwenlm/new-repo"])

    def test_config_includes_personal_accounts_and_live_mirrors(self) -> None:
        cfg = load_config()
        labs = {lab["id"]: lab for lab in cfg.ai_monitor.get("labs", [])}
        self.assertEqual(
            labs["claude"]["x_accounts"],
            ["AnthropicAI", "claudeai", "bcherny", "alexalbert__"],
        )
        self.assertEqual(
            labs["gemini"]["x_accounts"],
            ["GoogleDeepMind", "GeminiApp", "OfficialLoganK", "_mohansolo"],
        )
        self.assertIn("thsottiaux", labs["openai"]["x_accounts"])
        x_cfg = cfg.ai_monitor.get("x", {})
        self.assertEqual(
            set(x_cfg.get("personal_accounts", [])),
            {"bcherny", "alexalbert__", "OfficialLoganK", "_mohansolo", "thsottiaux"},
        )
        self.assertIn("https://rsshub.ktachibana.party", x_cfg.get("rsshub_mirrors", []))
        self.assertIn("https://rsshub.isrss.com", x_cfg.get("rsshub_mirrors", []))

    def test_personal_x_noise_filtering_and_seen_tracking(self) -> None:
        from src.models import AINewsAlertBatchSchema, AINewsBriefSchema
        from src.state import SeenStore

        now = datetime.now(timezone.utc)
        chatter_item = AINewsItem(
            id="ai_x:bcherny:1001",
            lab_id="claude",
            lab_name="Claude (Anthropic)",
            lab_color="#d97757",
            channel="x",
            source_name="@bcherny",
            title="@bcherny: We are hiring!",
            url="https://x.com/bcherny/status/1001",
            published_at=now,
            content="We are hiring!",
            author="@bcherny",
        )
        quota_item = AINewsItem(
            id="ai_x:thsottiaux:1002",
            lab_id="openai",
            lab_name="OpenAI",
            lab_color="#10a37f",
            channel="x",
            source_name="@thsottiaux",
            title="@thsottiaux: Put the Codex quota reset in the bag!",
            url="https://x.com/thsottiaux/status/1002",
            published_at=now,
            content="Global Codex quota reset for Plus and Pro users.",
            author="@thsottiaux",
        )
        official_item = AINewsItem(
            id="ai_x:openai:1003",
            lab_id="openai",
            lab_name="OpenAI",
            lab_color="#10a37f",
            channel="x",
            source_name="@OpenAI",
            title="@OpenAI: DevDay livestream",
            url="https://x.com/OpenAI/status/1003",
            published_at=now,
            content="Watch DevDay livestream.",
            author="@OpenAI",
        )

        # Case 1: only normal personal chatter -> 0 emails, no archive, but marked seen
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            state_file = tmp_dir / "seen.json"
            archive_dir = tmp_dir / "archive"
            SeedStore = SeenStore(state_file)
            SeedStore.mark_seen(["ai_x:seed:1"], now=now)
            SeedStore.save()

            only_chatter_batch = AINewsAlertBatchSchema(
                overview="routine",
                items=[
                    AINewsBriefSchema(
                        id=chatter_item.id,
                        headline_zh="招聘动态",
                        summary_zh="团队正在招聘。",
                        importance="normal",
                    )
                ],
            )
            with patch("src.ai_monitor.collect_ai_news", return_value=([chatter_item], [])), \
                 patch("src.ai_monitor.summarize_ai_news", return_value=(only_chatter_batch, "mock", [])), \
                 patch("src.ai_monitor.send_email") as mock_send:
                rc = run_ai_monitor_once(
                    state_path=state_file,
                    archive_dir=archive_dir,
                )
            self.assertEqual(rc, 0)
            mock_send.assert_not_called()
            self.assertFalse(archive_dir.exists())
            self.assertTrue(SeenStore(state_file).is_seen(chatter_item.id))

        # Case 2: mixed batch -> personal normal filtered out, personal high & official normal delivered, all 3 marked seen
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            state_file = tmp_dir / "seen.json"
            archive_dir = tmp_dir / "archive"
            seed = SeenStore(state_file)
            seed.mark_seen(["ai_x:seed:1"], now=now)
            seed.save()

            mixed_batch = AINewsAlertBatchSchema(
                overview="Codex 额度重置与社区动态",
                items=[
                    AINewsBriefSchema(id=chatter_item.id, headline_zh="招聘动态", summary_zh="团队正在招聘。", importance="normal"),
                    AINewsBriefSchema(id=quota_item.id, headline_zh="Codex 额度重置", summary_zh="Plus/Pro 额度已重置。", importance="high"),
                    AINewsBriefSchema(id=official_item.id, headline_zh="DevDay 直播预告", summary_zh="直播预告。", importance="normal"),
                ],
            )
            with patch("src.ai_monitor.collect_ai_news", return_value=([chatter_item, quota_item, official_item], [])), \
                 patch("src.ai_monitor.summarize_ai_news", return_value=(mixed_batch, "mock", [])), \
                 patch("src.ai_monitor.send_email") as mock_send:
                rc = run_ai_monitor_once(
                    state_path=state_file,
                    archive_dir=archive_dir,
                )
            self.assertEqual(rc, 0)
            mock_send.assert_called_once()
            html_sent = mock_send.call_args.kwargs["html_body"]
            self.assertIn("Codex 额度重置", html_sent)
            self.assertIn("DevDay 直播预告", html_sent)
            self.assertNotIn("招聘动态", html_sent)
            reloaded = SeenStore(state_file)
            self.assertTrue(reloaded.is_seen(chatter_item.id))
            self.assertTrue(reloaded.is_seen(quota_item.id))
            self.assertTrue(reloaded.is_seen(official_item.id))


if __name__ == "__main__":
    unittest.main()
