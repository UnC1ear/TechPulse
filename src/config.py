# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

import yaml
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class RuntimeConfig:
    raw: dict[str, Any]
    gemini_api_key: str
    gemini_model: str
    smtp_from: str
    smtp_password: str
    to_emails: list[str]
    github_token: str
    bilibili_cookie: str
    x_bearer_token: str = ""
    rsshub_base_url: str = ""
    rsshub_access_key: str = ""
    runner_label: str = ""

    smtp_host: str = ""
    smtp_port: int = 465
    smtp_username: str = ""
    smtp_security: str = "ssl"
    llm_provider: str = "gemini"
    openai_api_key: str = ""
    openai_base_url: str = ""
    openai_model: str = ""

    @property
    def llm_ready(self) -> bool:
        if self.llm_provider == "openai":
            return bool(self.openai_base_url and self.openai_model)
        return bool(self.gemini_api_key)

    def ordered_rsshub_mirrors(self, fallback_mirrors: list[str] | None = None) -> list[str]:
        """Return deduplicated RSSHub base URLs with self-hosted RSSHUB_BASE_URL first."""
        mirrors: list[str] = []
        seen: set[str] = set()
        candidates = [self.rsshub_base_url, *(fallback_mirrors or [])]
        for raw_url in candidates:
            base = str(raw_url or "").strip().rstrip("/")
            if base and base not in seen:
                seen.add(base)
                mirrors.append(base)
        return mirrors

    def build_rsshub_url(self, mirror: str, route: str) -> str:
        """Build a full RSSHub route URL, appending ?key=... only for self-hosted RSSHUB_BASE_URL."""
        base = str(mirror or "").strip().rstrip("/")
        path = "/" + str(route or "").lstrip("/")
        url = f"{base}{path}"
        self_base = self.rsshub_base_url.strip().rstrip("/")
        if self_base and base == self_base and self.rsshub_access_key:
            sep = "&" if "?" in url else "?"
            url = f"{url}{sep}key={quote(self.rsshub_access_key, safe='')}"
        return url

    def redact_secret(self, text: str) -> str:
        """Mask rsshub_access_key in logs and error messages."""
        if not self.rsshub_access_key or not text:
            return text
        masked = text.replace(self.rsshub_access_key, "***")
        encoded_key = quote(self.rsshub_access_key, safe="")
        if encoded_key:
            masked = masked.replace(encoded_key, "***")
        return masked

    @property
    def digest(self) -> dict[str, Any]:
        return self.raw.get("digest", {})

    @property
    def github(self) -> dict[str, Any]:
        return self.raw.get("github", {})

    @property
    def youtube(self) -> dict[str, Any]:
        return self.raw.get("youtube", {})

    @property
    def bilibili(self) -> dict[str, Any]:
        return self.raw.get("bilibili", {})

    @property
    def llm(self) -> dict[str, Any]:
        return self.raw.get("llm", {})

    @property
    def ai_monitor(self) -> dict[str, Any]:
        return self.raw.get("ai_monitor", {})


def load_config(config_path: Path | None = None) -> RuntimeConfig:
    load_dotenv(PROJECT_ROOT / ".env", override=False)
    with (config_path or PROJECT_ROOT / "config.yaml").open(encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}
    env = lambda name, default="": os.getenv(name, default).strip()
    sender = env("SMTP_FROM") or env("SMTP_USERNAME")
    provider = env("LLM_PROVIDER", "gemini").lower()
    if provider not in {"gemini", "openai"}:
        raise ValueError("LLM_PROVIDER must be gemini or openai")
    security = env("SMTP_SECURITY", "ssl").lower()
    if security not in {"ssl", "starttls", "none"}:
        raise ValueError("SMTP_SECURITY must be ssl, starttls or none")
    return RuntimeConfig(
        raw=raw,
        gemini_api_key=env("GEMINI_API_KEY"),
        gemini_model=env("GEMINI_MODEL") or raw.get("llm", {}).get("default_model", "gemini-2.5-flash"),
        smtp_from=sender, smtp_password=env("SMTP_PASSWORD"),
        to_emails=[v.strip() for v in env("TO_EMAILS", sender).split(",") if v.strip()],
        github_token=env("GITHUB_TOKEN"), bilibili_cookie=env("BILIBILI_COOKIE"),
        x_bearer_token=env("X_BEARER_TOKEN"),
        rsshub_base_url=env("RSSHUB_BASE_URL").rstrip("/"), rsshub_access_key=env("RSSHUB_ACCESS_KEY"),
        runner_label=env("DIGEST_RUNNER_LABEL", "TechPulse"),
        smtp_host=env("SMTP_HOST"), smtp_port=int(env("SMTP_PORT", "465" if security == "ssl" else "587")),
        smtp_username=env("SMTP_USERNAME"), smtp_security=security,
        llm_provider=provider, openai_api_key=env("OPENAI_API_KEY"),
        openai_base_url=env("OPENAI_BASE_URL"), openai_model=env("OPENAI_MODEL"),
    )
