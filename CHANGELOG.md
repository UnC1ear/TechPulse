# Changelog

All notable changes to **TechPulse** will be documented in this file.

## [0.2.0] - 2026-12-11

### Added
- **Unified CLI (`techpulse` / `python -m src.cli`)**: `weekly`, `monitor`, `doctor` (`--live` connectivity checks), and `site` subcommands, backed by `pyproject.toml`.
- **Multi-Channel Webhooks & Telegram (`src/notifier.py`)**: Auto-detected formatting for Discord, Slack, Feishu/Lark, DingTalk, Bark, Generic JSON webhooks, and Telegram Bot API (`TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`).
- **Static Archive Site & RSS 2.0 Feeds (`src/site_builder.py`)**: Responsive standalone reader (`index.html` with dark/light toggle, category filters, and search) plus `feed.xml`, `weekly.xml`, and `ai-news.xml`.
- **GitHub Actions Job Summary (`src/summary.py`)**: Appends rendered Markdown reports directly to `GITHUB_STEP_SUMMARY` with safe byte-size truncation.
- **Automated GitHub Pages Workflow (`.github/workflows/pages.yml`)**: Optional zero-server static site + RSS publishing via `ENABLE_PAGES=true` and `PUBLISH_ARCHIVE=true`.
- **Bilingual Documentation & Visual Previews**: English-first `README.md`, `README_ZH.md`, `docs/providers.md`, `docs/launch-kit.md`, sample reports in `examples/`, vector banner, rendered HTML previews, and 1280×640 Social Preview card.
- **Community Health Files**: `CONTRIBUTING.md`, `SECURITY.md`, Issue forms, and PR template.

## [0.1.0] - 2026-12-04

### Added
- Initial standalone release of TechPulse under **AGPL-3.0-only**.
- Weekly Tech Digest (`src/main.py`) across GitHub, YouTube, and Bilibili.
- 10-Lab AI Real-Time News Monitor (`src/ai_monitor.py`) with `bootstrap_silent` and `personal_accounts` noise filtering.
- Native Gemini SDK + OpenAI-compatible LLM support and optional SMTP email delivery.
- Zero-server GitHub Actions collection workflow with durable `actions-state` branch.
