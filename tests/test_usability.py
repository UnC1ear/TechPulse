from __future__ import annotations

import os
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import MagicMock, patch

from src.cli import main as cli_main
from src.config import PROJECT_ROOT, load_config
from src.notifier import (
    build_webhook_payload,
    detect_webhook_kind,
    format_telegram_text,
    send_webhooks,
)
from src.site_builder import build_site, markdown_to_html
from src.summary import MAX_SUMMARY_BYTES, write_github_step_summary


class UsabilityTests(unittest.TestCase):
    def _config(self, **env: str):
        with patch.dict(os.environ, env, clear=True), patch("src.config.load_dotenv"):
            return load_config()

    def test_detect_webhook_kind_and_payloads(self) -> None:
        cases = {
            "https://discord.com/api/webhooks/123/abc": "discord",
            "https://hooks.slack.com/services/T00/B00/XXX": "slack",
            "https://open.feishu.cn/open-apis/bot/v2/hook/abc": "feishu",
            "https://oapi.dingtalk.com/robot/send?access_token=secret": "dingtalk",
            "https://api.day.app/mykey": "bark",
            "https://example.com/hook": "generic",
        }
        items = [
            {
                "title": "vLLM release",
                "summary": "Faster KV cache scheduling",
                "url": "https://github.com/vllm-project/vllm",
                "meta": "Top Pick",
            }
        ]
        for url, expected_kind in cases.items():
            kind = detect_webhook_kind(url)
            self.assertEqual(kind, expected_kind)
            payload = build_webhook_payload(
                kind,
                event="weekly_digest",
                title="TechPulse Weekly",
                overview="Summary line",
                items=items,
                markdown_body="# TechPulse Weekly",
                report_url="https://example.github.io/TechPulse/weekly/2026-12-10.html",
            )
            self.assertIsInstance(payload, dict)
            self.assertTrue(payload)

        self.assertIn("embeds", build_webhook_payload(
            "discord", event="ai_news", title="T", overview="O", items=items, markdown_body="M"
        ))
        self.assertIn("blocks", build_webhook_payload(
            "slack", event="ai_news", title="T", overview="O", items=items, markdown_body="M"
        ))
        self.assertEqual(build_webhook_payload(
            "feishu", event="ai_news", title="T", overview="O", items=items, markdown_body="M"
        )["msg_type"], "interactive")
        self.assertEqual(build_webhook_payload(
            "dingtalk", event="ai_news", title="T", overview="O", items=items, markdown_body="M"
        )["msgtype"], "markdown")
        self.assertEqual(build_webhook_payload(
            "bark", event="ai_news", title="T", overview="O", items=items, markdown_body="M", report_url="https://x.test"
        )["url"], "https://x.test")

    def test_telegram_delivery_and_secret_redaction(self) -> None:
        cfg = self._config(
            WEBHOOK_URLS="https://oapi.dingtalk.com/robot/send?access_token=topsecret123",
            TELEGRAM_BOT_TOKEN="99999:tg-secret-token",
            TELEGRAM_CHAT_ID="-100123456",
        )
        text = format_telegram_text(
            "Alert <Test>",
            "Summary & details",
            [{"title": "Item <1>", "summary": "Body", "url": "https://example.com/?a=1&b=2"}],
        )
        self.assertNotIn("<Test>", text)
        self.assertIn("&lt;Test&gt;", text)

        client = MagicMock()
        with patch("src.notifier.httpx.Client") as factory:
            factory.return_value.__enter__.return_value = client
            delivered = send_webhooks(
                cfg,
                event="ai_news",
                title="AI Alert",
                overview="Overview",
                items=[{"title": "Model", "summary": "New", "url": "https://example.com"}],
                markdown_body="# AI Alert",
            )
        self.assertEqual(delivered, ["dingtalk", "telegram"])
        self.assertEqual(client.post.call_count, 2)

        client.post.side_effect = RuntimeError(
            "Failed posting to https://oapi.dingtalk.com/robot/send?access_token=topsecret123 with 99999:tg-secret-token"
        )
        with patch("src.notifier.httpx.Client") as factory:
            factory.return_value.__enter__.return_value = client
            with self.assertRaises(RuntimeError) as ctx:
                send_webhooks(
                    cfg,
                    event="ai_news",
                    title="AI Alert",
                    overview="Overview",
                    items=[],
                    markdown_body="# AI Alert",
                )
        err_msg = str(ctx.exception)
        self.assertNotIn("topsecret123", err_msg)
        self.assertNotIn("tg-secret-token", err_msg)

    def test_write_github_step_summary_and_truncation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            summary_file = Path(tmp) / "step_summary.md"
            with patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": str(summary_file)}):
                self.assertTrue(write_github_step_summary("# Weekly Report\n\nAll good."))
                content = summary_file.read_text(encoding="utf-8")
                self.assertIn("# Weekly Report", content)

                huge = "A" * (MAX_SUMMARY_BYTES + 50_000)
                summary_file.write_text("", encoding="utf-8")
                self.assertTrue(write_github_step_summary(huge))
                truncated = summary_file.read_text(encoding="utf-8")
                self.assertLessEqual(len(truncated.encode("utf-8")), MAX_SUMMARY_BYTES)
                self.assertIn("Truncated to fit GitHub Actions Job Summary limit", truncated)

        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(write_github_step_summary("# Ignored"))

    def test_site_builder_xss_escaping_samples_and_rss(self) -> None:
        html_out = markdown_to_html(
            "# Title <script>alert(1)</script>\n\n"
            "- **Bold** [ok](https://example.com/?a=1&b=2)\n"
            "- **Link**: https://example.org/post?x=1&y=2\n"
            "- ![img](https://example.com/demo.png)"
        )
        self.assertNotIn("<script>", html_out)
        self.assertIn("&lt;script&gt;", html_out)
        self.assertIn('href="https://example.com/?a=1&amp;b=2"', html_out)
        self.assertIn('href="https://example.org/post?x=1&amp;y=2"', html_out)
        self.assertIn('<img src="https://example.com/demo.png" alt="img"', html_out)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            empty_archive = tmp_path / "archive"
            empty_archive.mkdir()
            site_dir = tmp_path / "site"
            stats = build_site(
                empty_archive,
                site_dir,
                base_url="https://unc1ear.github.io/TechPulse",
                examples_dir=PROJECT_ROOT / "examples",
                include_examples=True,
            )
            self.assertEqual(stats["sample"], 2)
            self.assertTrue((site_dir / ".nojekyll").exists())
            self.assertTrue((site_dir / "index.html").exists())
            self.assertTrue((site_dir / "weekly" / "weekly-digest-sample.html").exists())
            self.assertTrue((site_dir / "ai-news" / "ai-news-sample.html").exists())

            for feed_name in ("feed.xml", "weekly.xml", "ai-news.xml"):
                xml_text = (site_dir / feed_name).read_text(encoding="utf-8")
                root = ET.fromstring(xml_text)
                self.assertEqual(root.tag, "rss")
                items = root.findall("./channel/item")
                self.assertGreaterEqual(len(items), 1)

    def test_cli_doctor_and_site(self) -> None:
        with patch.dict(os.environ, {}, clear=True), patch("src.config.load_dotenv"):
            self.assertEqual(cli_main(["doctor"]), 0)

        with patch.dict(os.environ, {"SMTP_HOST": "smtp.example.com"}, clear=True), patch("src.config.load_dotenv"):
            self.assertEqual(cli_main(["doctor"]), 1)

        with patch.dict(os.environ, {"WEBHOOK_URLS": "ftp://invalid.example/hook"}, clear=True), patch("src.config.load_dotenv"):
            self.assertEqual(cli_main(["doctor"]), 1)

        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "out-site"
            rc = cli_main([
                "site",
                "--archive-dir", str(Path(tmp) / "missing-archive"),
                "--output-dir", str(out_dir),
                "--include-examples",
            ])
            self.assertEqual(rc, 0)
            self.assertTrue((out_dir / "index.html").exists())
            self.assertTrue((out_dir / "feed.xml").exists())


if __name__ == "__main__":
    unittest.main()
