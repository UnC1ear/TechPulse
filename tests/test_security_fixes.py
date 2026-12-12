from __future__ import annotations

import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import httpx

from src.ai_monitor import run_ai_monitor_once
from src.config import RuntimeConfig
from src.fetchers.ai_official import canonicalize_url
from src.fetchers.bilibili import _apply_bilibili_cookies
from src.mailer import send_email
from src.models import (
    AINewsItem,
    DigestItemSchema,
    DigestSectionSchema,
    DigestSourceRef,
    RawItem,
    WeeklyDigestSchema,
)
from src.notifier import build_webhook_payload, format_telegram_text
from src.summarizer import _sanitize_digest_urls
from src.utils import safe_hex_color, safe_http_url, sanitize_header_value


class SecurityAndReliabilityFixTests(unittest.TestCase):
    def test_bilibili_cookie_domain_scoped_not_leaked_to_third_party(self):
        seen_cookies: dict[str, str] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen_cookies[request.url.host] = request.headers.get("cookie", "")
            return httpx.Response(200, text="ok")

        with httpx.Client(transport=httpx.MockTransport(handler)) as client:
            _apply_bilibili_cookies(client, "SESSDATA=secret_sess; buvid3=abc123")
            client.get("https://api.bilibili.com/x/web-interface/nav")
            client.get("https://rsshub.app/bilibili/user/video/1")

        self.assertIn("SESSDATA=secret_sess", seen_cookies["api.bilibili.com"])
        self.assertEqual(seen_cookies["rsshub.app"], "")

    def test_redact_secret_masks_all_configured_secrets(self):
        cfg = RuntimeConfig(
            raw={},
            gemini_api_key="gem-secret-1",
            gemini_model="gemini-3.8-flash",
            smtp_from="a@example.com",
            smtp_password="smtp-secret-2",
            to_emails=[],
            github_token="ghp_secret_3",
            bilibili_cookie="SESSDATA=bili_4; buvid3=x",
            x_bearer_token="x-secret-5",
            rsshub_access_key="rss-secret-7",
            openai_api_key="sk-openai-8",
            webhook_urls=["https://discord.com/api/webhooks/12345/secret_hook_token"],
            telegram_bot_token="99999:tg-secret-9",
        )
        raw = (
            "gem-secret-1 smtp-secret-2 ghp_secret_3 SESSDATA=bili_4; buvid3=x "
            "x-secret-5 rss-secret-7 sk-openai-8 "
            "https://discord.com/api/webhooks/12345/secret_hook_token "
            "99999:tg-secret-9 https://oapi.dingtalk.com/robot/send?access_token=ding_secret_10"
        )
        masked = cfg.redact_secret(raw)
        for token in (
            "gem-secret-1",
            "smtp-secret-2",
            "ghp_secret_3",
            "bili_4",
            "x-secret-5",
            "rss-secret-7",
            "sk-openai-8",
            "secret_hook_token",
            "tg-secret-9",
            "ding_secret_10",
        ):
            self.assertNotIn(token, masked)
        self.assertIn("https://discord.com/***", masked)

    def test_url_color_and_header_sanitization(self):
        self.assertEqual(safe_http_url("https://example.com/a"), "https://example.com/a")
        self.assertEqual(safe_http_url("javascript:alert(1)"), "")
        self.assertEqual(safe_http_url("data:text/html,hi"), "")
        self.assertEqual(safe_hex_color("#1a2B3c"), "#1a2B3c")
        self.assertEqual(safe_hex_color("red;background:url(x)"), "#2563eb")
        self.assertEqual(sanitize_header_value("Hello\r\nBcc: evil@example.com"), "Hello Bcc: evil@example.com")
        self.assertEqual(canonicalize_url("javascript:alert(1)"), "")
        self.assertEqual(canonicalize_url("data:text/html,hi"), "")

    def test_send_email_strips_header_injection(self):
        cfg = RuntimeConfig(
            raw={},
            gemini_api_key="",
            gemini_model="",
            smtp_from="sender@example.com\r\nBcc: attacker@example.com",
            smtp_password="pw",
            to_emails=["to@example.com\r\nCc: evil@example.com"],
            github_token="",
            bilibili_cookie="",
            smtp_host="smtp.example.com",
            smtp_username="sender@example.com",
            smtp_security="ssl",
        )
        with patch("src.mailer.smtplib.SMTP_SSL") as smtp:
            send_email(cfg, "Sub\r\nBcc: x@y.com", "<p>Hi</p>", "Hi", sender_name="Pulse\r\nX-Test: 1")
        msg = smtp.return_value.__enter__.return_value.send_message.call_args.args[0]
        self.assertNotIn("\n", msg["Subject"])
        self.assertNotIn("\r", msg["Subject"])
        self.assertNotIn("\n", msg["From"])
        self.assertNotIn("\n", msg["To"])

    def test_sanitize_digest_urls_drops_fabricated_and_unsafe_links(self):
        candidates = [
            RawItem(
                id="github:repo:a/b",
                platform="github",
                title="Repo",
                url="https://github.com/a/b",
                author="a",
                published_at=datetime.now(timezone.utc),
            )
        ]
        digest = WeeklyDigestSchema(
            week_summary="summary",
            top_picks=[
                DigestItemSchema(
                    title="T",
                    one_liner="O",
                    analysis="A",
                    why_it_matters="W",
                    tags=["t"],
                    source_ids=["github:repo:a/b"],
                    sources=[
                        DigestSourceRef(platform="github", label="bad", url="javascript:alert(1)"),
                        DigestSourceRef(platform="github", label="fake", url="https://evil.example/phish"),
                    ],
                )
            ],
            sections=[DigestSectionSchema(topic="AI", items=[])],
        )
        cleaned = _sanitize_digest_urls(digest, candidates)
        urls = [s.url for s in cleaned.top_picks[0].sources]
        self.assertEqual(urls, ["https://github.com/a/b"])

    def test_notifier_drops_unsafe_urls(self):
        items = [{"title": "X", "summary": "S", "url": "javascript:alert(1)", "meta": "AI"}]
        discord = build_webhook_payload(
            "discord",
            event="ai_news",
            title="Title",
            overview="Over",
            items=items,
            markdown_body="Body",
            report_url="javascript:alert(2)",
        )
        self.assertNotIn("url", discord["embeds"][0])
        self.assertNotIn("javascript:", discord["embeds"][0]["fields"][0]["value"])
        tg = format_telegram_text("T", "O", items, report_url="javascript:alert(2)")
        self.assertNotIn("javascript:", tg)

    def test_first_run_with_labs_filter_skips_global_bootstrap_state(self):
        now = datetime.now(timezone.utc)
        item = AINewsItem(
            id="ai_web:claude:https://www.anthropic.com/news/post-1",
            lab_id="claude",
            lab_name="Claude (Anthropic)",
            lab_color="#d97757",
            channel="official_web",
            source_name="Anthropic News",
            title="Post 1",
            url="https://www.anthropic.com/news/post-1",
            published_at=now,
            content="Body",
        )
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "ai_news_seen.json"
            with patch.dict(os.environ, {}, clear=True), patch("src.config.load_dotenv"), \
                 patch("src.ai_monitor.collect_ai_news", return_value=([item], [])):
                rc = run_ai_monitor_once(labs=["claude"], state_path=state_path)
            self.assertEqual(rc, 0)
            self.assertFalse(state_path.exists())


if __name__ == "__main__":
    unittest.main()
