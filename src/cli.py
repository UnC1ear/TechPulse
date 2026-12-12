# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import argparse
import logging
import smtplib
import ssl
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx

from src.ai_monitor import run_ai_monitor_once
from src.config import PROJECT_ROOT, RuntimeConfig, load_config
from src.main import run_pipeline
from src.notifier import detect_webhook_kind
from src.site_builder import build_site

logger = logging.getLogger("techpulse.cli")


def _print_check(level: str, area: str, detail: str) -> None:
    print(f"[{level}] {area}: {detail}")


def _run_live_checks(cfg: RuntimeConfig) -> tuple[int, int]:
    fails = 0
    warns = 0
    headers = {"Accept": "application/vnd.github+json"}
    if cfg.github_token:
        headers["Authorization"] = f"Bearer {cfg.github_token}"

    try:
        with httpx.Client(timeout=10.0, follow_redirects=False) as client:
            resp = client.get("https://api.github.com/rate_limit", headers=headers)
            resp.raise_for_status()
            core = resp.json().get("resources", {}).get("core", {})
            _print_check(
                "OK",
                "Live GitHub API",
                f"reachable (remaining {core.get('remaining', '?')}/{core.get('limit', '?')})",
            )
            if cfg.rsshub_base_url:
                r_resp = client.get(cfg.rsshub_base_url)
                _print_check("OK", "Live RSSHub", f"HTTP {r_resp.status_code} at {cfg.rsshub_base_url}")
    except Exception as exc:
        warns += 1
        _print_check("WARN", "Live HTTP", cfg.redact_secret(str(exc)))

    if cfg.smtp_host:
        try:
            ctx = ssl.create_default_context()
            if cfg.smtp_security == "ssl":
                conn = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=10, context=ctx)
            else:
                conn = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=10)
            with conn as server:
                if cfg.smtp_security == "starttls":
                    server.starttls(context=ctx)
                if cfg.smtp_username:
                    server.login(cfg.smtp_username, cfg.smtp_password)
            _print_check("OK", "Live SMTP", f"authenticated to {cfg.smtp_host}:{cfg.smtp_port}")
        except Exception as exc:
            fails += 1
            _print_check("FAIL", "Live SMTP", cfg.redact_secret(str(exc)))

    return fails, warns


def run_doctor(*, config_path: Path | None = None, live: bool = False) -> int:
    """Validate TechPulse environment, config.yaml, LLM, SMTP, and webhook targets."""
    fails = 0
    warns = 0

    if sys.version_info >= (3, 11):
        _print_check("OK", "Python", f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}")
    else:
        fails += 1
        _print_check("FAIL", "Python", "Python 3.11+ is required")

    try:
        cfg = load_config(config_path)
    except Exception as exc:
        _print_check("FAIL", "Config", str(exc))
        return 1

    labs = cfg.ai_monitor.get("labs") or []
    yt_channels = cfg.youtube.get("channels") or []
    bili_ups = cfg.bilibili.get("ups") or []
    _print_check(
        "OK",
        "config.yaml",
        f"{len(labs)} AI labs, {len(yt_channels)} YouTube channels, {len(bili_ups)} Bilibili UPs",
    )

    if cfg.llm_provider == "gemini":
        if cfg.gemini_api_key:
            _print_check("OK", "LLM (gemini)", f"API key set, default model={cfg.gemini_model}")
        else:
            warns += 1
            _print_check("WARN", "LLM (gemini)", "GEMINI_API_KEY not set; fallback summaries will be used")
    elif cfg.llm_provider == "openai":
        if cfg.openai_base_url and cfg.openai_model:
            key_state = "key set" if cfg.openai_api_key else "no key (local/authless)"
            _print_check("OK", "LLM (openai)", f"base={cfg.openai_base_url}, model={cfg.openai_model}, {key_state}")
        else:
            warns += 1
            _print_check("WARN", "LLM (openai)", "OPENAI_BASE_URL or OPENAI_MODEL missing; fallback summaries will be used")

    if cfg.smtp_host:
        if not cfg.smtp_from or not cfg.to_emails:
            fails += 1
            _print_check("FAIL", "SMTP", "SMTP_HOST is set, but SMTP_FROM/SMTP_USERNAME or TO_EMAILS is missing")
        else:
            _print_check(
                "OK",
                "SMTP",
                f"{cfg.smtp_host}:{cfg.smtp_port} ({cfg.smtp_security}) -> {len(cfg.to_emails)} recipient(s)",
            )
    else:
        _print_check("OK", "SMTP", "disabled (archive-only mode)")

    if cfg.webhook_urls:
        bad_urls = []
        kinds = []
        for url in cfg.webhook_urls:
            parts = urlsplit(url)
            if parts.scheme not in {"http", "https"} or not parts.netloc:
                bad_urls.append(cfg.redact_secret(url))
            else:
                kinds.append(detect_webhook_kind(url))
        if bad_urls:
            fails += 1
            _print_check("FAIL", "Webhooks", f"invalid URL(s): {', '.join(bad_urls)}")
        else:
            _print_check("OK", "Webhooks", f"{len(kinds)} target(s) configured ({', '.join(kinds)})")
    else:
        _print_check("OK", "Webhooks", "none configured")

    if bool(cfg.telegram_bot_token) ^ bool(cfg.telegram_chat_id):
        fails += 1
        _print_check("FAIL", "Telegram", "both TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are required together")
    elif cfg.telegram_bot_token and cfg.telegram_chat_id:
        _print_check("OK", "Telegram", f"configured for chat_id={cfg.telegram_chat_id}")

    enhancers = [
        name
        for name, present in [
            ("GITHUB_TOKEN", bool(cfg.github_token)),
            ("BILIBILI_COOKIE", bool(cfg.bilibili_cookie)),
            ("X_BEARER_TOKEN", bool(cfg.x_bearer_token)),
            ("RSSHUB_BASE_URL", bool(cfg.rsshub_base_url)),
            ("SITE_BASE_URL", bool(cfg.site_base_url)),
        ]
        if present
    ]
    if enhancers:
        _print_check("OK", "Enhancers", ", ".join(enhancers))
    else:
        warns += 1
        _print_check("WARN", "Enhancers", "no optional tokens set (using public endpoints & fallback mirrors)")

    if live:
        live_fails, live_warns = _run_live_checks(cfg)
        fails += live_fails
        warns += live_warns

    print(f"\nDoctor summary: {fails} failure(s), {warns} warning(s).")
    return 1 if fails > 0 else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="techpulse",
        description="TechPulse CLI: weekly tech digest, 10-lab AI news monitor, static site/RSS builder, and config doctor.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    weekly = sub.add_parser("weekly", help="Run the Weekly Tech Digest pipeline")
    weekly.add_argument("--dry-run", action="store_true", help="Write preview/ files without sending or updating state")
    weekly.add_argument("--skip-email", action="store_true", help="Skip SMTP email delivery")
    weekly.add_argument("--skip-webhook", action="store_true", help="Skip Webhook & Telegram delivery")
    weekly.add_argument("--no-state-update", action="store_true", help="Do not update state/ or archive/")
    weekly.add_argument("--mock-llm", action="store_true", help="Skip LLM calls and use deterministic fallback")
    weekly.add_argument("--days", type=int, default=None, help="Override digest.lookback_days")
    weekly.add_argument("--config", type=Path, default=None, help="Custom config.yaml path")

    monitor = sub.add_parser("monitor", help="Run the 10-Lab AI Real-Time News Monitor")
    monitor.add_argument("--dry-run", action="store_true", help="Write preview/ files without sending or updating state")
    monitor.add_argument("--skip-email", action="store_true", help="Skip SMTP email delivery")
    monitor.add_argument("--skip-webhook", action="store_true", help="Skip Webhook & Telegram delivery")
    monitor.add_argument("--no-state-update", action="store_true", help="Do not update state/ or archive/")
    monitor.add_argument("--mock-llm", action="store_true", help="Skip LLM calls and use raw excerpts")
    monitor.add_argument("--force-send", action="store_true", help="Bypass bootstrap_silent on first run")
    monitor.add_argument("--labs", type=str, default="", help="Comma-separated lab IDs (e.g. claude,openai,deepseek)")
    monitor.add_argument("--watch", action="store_true", help="Poll continuously on --interval seconds")
    monitor.add_argument("--interval", type=int, default=300, help="Polling interval in seconds (default: 300)")
    monitor.add_argument("--config", type=Path, default=None, help="Custom config.yaml path")

    doctor = sub.add_parser("doctor", help="Validate environment, config.yaml, LLM, SMTP, and webhook settings")
    doctor.add_argument("--config", type=Path, default=None, help="Custom config.yaml path")
    doctor.add_argument("--live", action="store_true", help="Also run lightweight network/SMTP connectivity checks")

    site = sub.add_parser("site", help="Build static archive site and RSS 2.0 feeds")
    site.add_argument("--archive-dir", type=Path, default=PROJECT_ROOT / "archive", help="Markdown archive directory")
    site.add_argument("--output-dir", type=Path, default=PROJECT_ROOT / "site", help="Generated static site directory")
    site.add_argument("--base-url", type=str, default="", help="Public site URL for RSS links (e.g. https://user.github.io/TechPulse)")
    site.add_argument("--include-examples", action="store_true", help="Use examples/ samples when archive/ is empty")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "weekly":
        return run_pipeline(
            dry_run=args.dry_run,
            skip_email=args.skip_email,
            skip_webhook=args.skip_webhook,
            no_state_update=args.no_state_update,
            mock_llm=args.mock_llm,
            days_override=args.days,
            config_path=args.config,
        )

    if args.command == "monitor":
        labs = [s.strip() for s in args.labs.split(",") if s.strip()] if args.labs else None
        if not args.watch:
            return run_ai_monitor_once(
                dry_run=args.dry_run,
                skip_email=args.skip_email,
                skip_webhook=args.skip_webhook,
                no_state_update=args.no_state_update,
                mock_llm=args.mock_llm,
                force_send=args.force_send,
                labs=labs,
                config_path=args.config,
            )
        interval = max(30, args.interval)
        logger.info("Starting TechPulse AI monitor in watch mode every %ds...", interval)
        try:
            while True:
                try:
                    run_ai_monitor_once(
                        dry_run=args.dry_run,
                        skip_email=args.skip_email,
                        skip_webhook=args.skip_webhook,
                        no_state_update=args.no_state_update,
                        mock_llm=args.mock_llm,
                        force_send=args.force_send,
                        labs=labs,
                        config_path=args.config,
                    )
                except Exception:
                    logger.exception("Monitor cycle failed; retrying on next interval")
                time.sleep(interval)
        except KeyboardInterrupt:
            logger.info("Stopped watch mode.")
            return 0

    if args.command == "doctor":
        return run_doctor(config_path=args.config, live=args.live)

    if args.command == "site":
        stats = build_site(
            archive_dir=args.archive_dir,
            output_dir=args.output_dir,
            base_url=args.base_url,
            examples_dir=PROJECT_ROOT / "examples",
            include_examples=args.include_examples,
        )
        print(
            f"Built static site in {args.output_dir}: "
            f"{stats['total']} report(s) ({stats['weekly']} weekly, {stats['ai_news']} ai-news, {stats['sample']} sample)."
        )
        return 0

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
