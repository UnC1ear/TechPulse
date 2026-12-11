# ADR 0001: Standalone Open-Source Collector Architecture

## Context

TechPulse began as a personal technical intelligence pipeline coupled with private chat-bot protocols and deployment scripts. To make the core intelligence engine broadly usable, auditable, and zero-server-ready for the wider developer community, the collector needed to stand completely on its own without requiring external messaging bridge servers.

## Decision

1. **Zero-Mandatory-Infrastructure Core**: The standalone repository includes only the collection, summarization, deduplication, Markdown archiving, static HTML + RSS generation, optional SMTP email, and lightweight Webhook/Telegram delivery modules.
2. **Provider-Agnostic LLM Layer**: Keep native Google Gemini SDK support (`google-genai`) while providing a first-class OpenAI-compatible Chat Completions adapter (`src/llm_client.py`) validated against the exact same Pydantic schemas, plus deterministic fallbacks when no model key is configured.
3. **Zero-Server Persistence via GitHub Actions**: Use an orphan `actions-state` branch for deduplication state (and opt-in `archive/` publishing), paired with workflow Job Summaries and GitHub Pages.
4. **Copyleft License**: Release the standalone source under **AGPL-3.0-only**.

## Consequences

- Anyone can fork TechPulse and get weekly digests, AI lab alerts, RSS feeds, and webhook notifications in minutes without provisioning a VPS or database.
- Self-hosted deployments remain simple via the unified `techpulse` CLI, `cron`, or `--watch` mode.
