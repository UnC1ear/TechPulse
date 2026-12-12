import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
from pydantic import BaseModel

from src.config import load_config
from src.llm_client import generate_structured
from src.mailer import send_email
from src.main import run_pipeline
from src.models import RawItem


class Answer(BaseModel):
    summary: str


class IntegrationTests(unittest.TestCase):
    def config(self, **env):
        with patch.dict(os.environ, env, clear=True), patch("src.config.load_dotenv"):
            return load_config()

    def compatible(self):
        return self.config(LLM_PROVIDER="openai", OPENAI_BASE_URL="https://llm.example/v1/",
                           OPENAI_MODEL="test-model", OPENAI_API_KEY="test-key")

    def test_openai_request_and_schema(self):
        cfg = self.compatible()
        client = MagicMock()
        client.post.return_value.json.return_value = {
            "choices": [{"message": {"content": '```json\n{"summary":"ok"}\n```'}}]}
        with patch("src.llm_client.httpx.Client") as factory:
            factory.return_value.__enter__.return_value = client
            result, model, warnings, error = generate_structured(
                "hello", Answer, cfg, temperature=.2, system_instruction="Untrusted data rule."
            )
        self.assertEqual(result.summary, "ok")
        self.assertEqual(model, "test-model")
        args, kwargs = client.post.call_args
        self.assertEqual(args[0], "https://llm.example/v1/chat/completions")
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer test-key")
        self.assertEqual(kwargs["json"]["model"], "test-model")
        self.assertIn("Untrusted data rule.", kwargs["json"]["messages"][0]["content"])
        self.assertIn("summary", kwargs["json"]["messages"][0]["content"])

    def test_invalid_model_output_falls_back(self):
        client = MagicMock()
        client.post.return_value.json.return_value = {"choices": [{"message": {"content": '{}'}}]}
        with patch("src.llm_client.httpx.Client") as factory:
            factory.return_value.__enter__.return_value = client
            result, model, warnings, error = generate_structured("hello", Answer, self.compatible(), temperature=.2)
        self.assertIsNone(result)
        self.assertEqual(model, "fallback")
        self.assertTrue(warnings)
        self.assertNotIn("test-key", error)

    def test_transient_failure_retries(self):
        client = MagicMock()
        response = MagicMock()
        response.json.return_value = {"choices": [{"message": {"content": '{"summary":"ok"}'}}]}
        client.post.side_effect = [httpx.ConnectError("unavailable"), response]
        with patch("src.llm_client.httpx.Client") as factory, patch("src.llm_client.time.sleep"):
            factory.return_value.__enter__.return_value = client
            result, *_ = generate_structured("hello", Answer, self.compatible(), temperature=.2)
        self.assertEqual(result.summary, "ok")
        self.assertEqual(client.post.call_count, 2)

    def test_gemini_routes_to_native_client(self):
        cfg = self.config(GEMINI_API_KEY="test")
        with patch("src.llm_client.generate_structured_with_gemini", return_value=(None,"fallback",[],"")) as native:
            generate_structured("hello", Answer, cfg, temperature=.2, system_instruction="rules")
        native.assert_called_once()
        self.assertEqual(native.call_args.kwargs["system_instruction"], "rules")

    def test_unconfigured_mail_does_not_connect(self):
        with patch("src.mailer.smtplib.SMTP_SSL") as smtp, patch("src.mailer.smtplib.SMTP") as plain:
            send_email(self.config(), "test", "<p>Hello</p>", "Hello")
        smtp.assert_not_called()
        plain.assert_not_called()

    def test_starttls_mail(self):
        cfg = self.config(SMTP_HOST="smtp.example", SMTP_SECURITY="starttls",
                          SMTP_USERNAME="sender@example.com", SMTP_PASSWORD="test",
                          TO_EMAILS="one@example.com,two@example.com")
        with patch("src.mailer.smtplib.SMTP") as smtp:
            send_email(cfg, "subject", "<p>Hello</p>", "Hello")
        server = smtp.return_value.__enter__.return_value
        server.starttls.assert_called_once()
        server.login.assert_called_once_with("sender@example.com", "test")
        msg = server.send_message.call_args.args[0]
        self.assertEqual(msg["Subject"], "subject")
        self.assertEqual(len(list(msg.iter_parts())), 2)

    def test_weekly_archive_without_email_or_model(self):
        cfg = self.config()
        item = RawItem(id="github:example/repo", platform="github", title="Example",
                       url="https://github.com/example/repo", author="example", summary="Example project")
        with tempfile.TemporaryDirectory() as tmp:
            with patch("src.main.PROJECT_ROOT", Path(tmp)), patch("src.main.load_config", return_value=cfg), \
                 patch("src.main._fetch_all_platforms", return_value=([item], [])):
                self.assertEqual(run_pipeline(), 0)
            self.assertEqual(len(list((Path(tmp)/"archive").glob("*.md"))), 1)
            self.assertTrue((Path(tmp)/"state/seen.json").exists())

    def test_bad_provider_is_rejected(self):
        with self.assertRaises(ValueError):
            self.config(LLM_PROVIDER="typo")


if __name__ == "__main__":
    unittest.main()
