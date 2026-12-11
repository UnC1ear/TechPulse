<div align="center">
  <img src="docs/assets/banner.svg" alt="TechPulse Banner" width="100%" />

  <p>
    <strong>English</strong> | <a href="README_ZH.md">简体中文</a>
  </p>

  <p>
    <a href="https://unc1ear.github.io/TechPulse/">
      <img src="https://img.shields.io/badge/Live%20Demo-GitHub%20Pages-2563eb?style=flat-square" alt="Live Demo" />
    </a>
    <a href="https://unc1ear.github.io/TechPulse/feed.xml">
      <img src="https://img.shields.io/badge/RSS-feed.xml-f97316?style=flat-square&logo=rss&logoColor=white" alt="RSS Feed" />
    </a>
    <a href="https://github.com/UnC1ear/TechPulse/actions/workflows/ci.yml">
      <img src="https://img.shields.io/github/actions/workflow/status/UnC1ear/TechPulse/ci.yml?branch=main&label=Tests&style=flat-square" alt="Tests" />
    </a>
    <a href="https://github.com/UnC1ear/TechPulse/actions/workflows/techpulse.yml">
      <img src="https://img.shields.io/github/actions/workflow/status/UnC1ear/TechPulse/techpulse.yml?branch=main&label=TechPulse%20Collector&style=flat-square" alt="TechPulse Workflow" />
    </a>
    <a href="LICENSE">
      <img src="https://img.shields.io/badge/License-AGPL--3.0-blue?style=flat-square" alt="License: AGPL-3.0" />
    </a>
    <img src="https://img.shields.io/badge/Python-3.11%2B-3776ab?style=flat-square&logo=python&logoColor=white" alt="Python 3.11+" />
  </p>

  <p>
    <strong>Automated Weekly Tech Digest &amp; 10-Lab AI Real-Time Radar</strong><br />
    Monitor GitHub, YouTube, Bilibili, and 10 Global &amp; China AI Labs — summarize with your own LLM and deliver via GitHub Pages, RSS, Job Summary, Email, or Webhooks.<br />
    <a href="https://unc1ear.github.io/TechPulse/"><strong>Live Reader Demo</strong></a> ·
    <a href="https://unc1ear.github.io/TechPulse/feed.xml"><strong>RSS (All)</strong></a> ·
    <a href="https://unc1ear.github.io/TechPulse/weekly.xml"><strong>Weekly RSS</strong></a> ·
    <a href="https://unc1ear.github.io/TechPulse/ai-news.xml"><strong>AI Alerts RSS</strong></a>
  </p>
</div>

---

## Why TechPulse?

Most news aggregators either drown you in raw RSS noise or cover only Western sources with opaque SaaS lock-in. **TechPulse** is a self-contained, zero-server-capable intelligence pipeline built for engineers:

- **10 Global + China AI Labs in One Radar**: Tracks official blogs, X/Twitter, GitHub orgs/releases, and Hugging Face (filtering out noisy `GGUF`/`AWQ`/`FP8` quantization derivatives automatically) across **Claude, Gemini, OpenAI, Grok, DeepSeek, Qwen, Kimi, Zhipu GLM, ByteDance Seed, and MiniMax**.
- **Cross-Platform Weekly Synthesis**: Combines **GitHub** (Trending across 5 languages + Search API + watched releases + README excerpts), **YouTube** (RSS + best-effort transcripts), and **Bilibili** (creators + tech ranking + WBI/RSSHub fallback) into one structured digest instead of raw link dumps.
- **Zero-Server by Default**: Run completely free on **GitHub Actions** with built-in **Job Summary** previews, an automated **GitHub Pages + RSS 2.0** reader site, and durable deduplication state stored on an orphan `actions-state` branch.
- **Bring Your Own LLM & Safe Fallbacks**: Supports native **Google Gemini** (`google-genai`) and any **OpenAI-compatible** endpoint (**DeepSeek, OpenAI, OpenRouter, Groq, Ollama, vLLM**). If an API key is missing or rate-limited, TechPulse degrades gracefully to deterministic digests without losing updates.
- **Deliver Anywhere**: Archive to Markdown, publish static HTML + RSS feeds (`feed.xml`, `weekly.xml`, `ai-news.xml`), send styled HTML emails via SMTP, or push directly to **Discord, Slack, Feishu/Lark, DingTalk, Telegram, Bark, or custom Webhooks**.

---

## Output Previews

<table>
  <tr>
    <td width="50%" valign="top">
      <h4 align="center">Weekly Tech Digest</h4>
      <a href="examples/weekly-digest-sample.md">
        <img src="docs/assets/preview-weekly.png" alt="Weekly Tech Digest Preview" width="100%" />
      </a>
      <p align="center"><a href="examples/weekly-digest-sample.md">Read full Markdown sample →</a></p>
    </td>
    <td width="50%" valign="top">
      <h4 align="center">10-Lab AI Real-Time Alert</h4>
      <a href="examples/ai-news-sample.md">
        <img src="docs/assets/preview-ai-alert.png" alt="AI Lab Real-Time Alert Preview" width="100%" />
      </a>
      <p align="center"><a href="examples/ai-news-sample.md">Read full Markdown sample →</a></p>
    </td>
  </tr>
</table>

---

## Architecture

```mermaid
flowchart LR
    Trigger["GitHub Actions / CLI / Cron"] --> Weekly["Weekly Digest<br/>(src/main.py)"]
    Trigger --> Monitor["10-Lab AI Monitor<br/>(src/ai_monitor.py)"]

    Weekly --> SourcesW["GitHub · YouTube · Bilibili"]
    Monitor --> SourcesA["Official Blogs · X · GitHub Orgs · HuggingFace"]

    SourcesW --> LLM["LLM Engine<br/>Gemini SDK / OpenAI-Compatible<br/>(+ Deterministic Fallback)"]
    SourcesA --> LLM

    LLM --> Render["HTML & Markdown Renderers"]
    Render --> Archive["Markdown Archive + SeenStore"]
    Render --> Summary["GitHub Actions Job Summary"]
    Render --> Site["Static Site + RSS 2.0<br/>(src/site_builder.py)"]
    Render --> Mail["Optional SMTP Email"]
    Render --> Hooks["Discord · Slack · Feishu · DingTalk · Telegram · Bark"]
```

---

## Covered AI Labs (10)

| Region | Lab | Official Site / Blog | X / Twitter | GitHub | Hugging Face |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Global | **Claude (Anthropic)** | Anthropic News & Engineering | `@AnthropicAI`, `@claudeai`, `@bcherny`, `@alexalbert__` | — | — |
| Global | **Gemini (Google DeepMind)** | Gemini Blog & DeepMind Blog | `@GoogleDeepMind`, `@GeminiApp`, `@OfficialLoganK`, `@_mohansolo` | — | — |
| Global | **OpenAI** | OpenAI News | `@OpenAI`, `@OpenAIDevs`, `@thsottiaux` | — | — |
| Global | **Grok (xAI)** | xAI News | `@xai`, `@grok` | — | — |
| China | **DeepSeek** | DeepSeek News | `@deepseek_ai` | `deepseek-ai` | `deepseek-ai` |
| China | **Qwen (Alibaba)** | Qwen Blog | `@Alibaba_Qwen` | `QwenLM` | `Qwen` |
| China | **Kimi (Moonshot AI)** | Moonshot AI | `@Kimi_Moonshot` | `MoonshotAI` | `moonshotai` |
| China | **Zhipu AI (GLM)** | Z.ai / GLM Releases | `@Zai_org`, `@Zhipu_AI` | `zai-org` | `zai-org` |
| China | **ByteDance Seed** | Seed Blog | `@ByteDance_Seed` | `ByteDance-Seed` | `ByteDance-Seed` |
| China | **MiniMax** | MiniMax News | `@MiniMax__AI` | `MiniMax-AI` | `MiniMaxAI` |

> Personal X accounts (`personal_accounts` in `config.yaml`) automatically suppress `normal`-level chatter/hiring tweets while still pushing `high` and `medium` announcements. First-run `bootstrap_silent: true` records baseline items without spamming historical posts.

---

## 3-Minute Quick Start

### Option A: Zero-Server on GitHub Actions (Recommended)

1. **Fork** this repository and enable **Actions** in your fork.
2. Go to **Settings → Secrets and variables → Actions** and add your LLM credentials (skip if you only want raw fallback archives):
   - **Gemini**: Secret `GEMINI_API_KEY`
   - **DeepSeek / OpenAI-compatible**: Variable `LLM_PROVIDER=openai`, `OPENAI_BASE_URL=https://api.deepseek.com`, `OPENAI_MODEL=deepseek-flash`, and Secret `OPENAI_API_KEY`
3. *(Optional)* Add delivery channels:
   - **Webhooks / Telegram**: Secret `WEBHOOK_URLS` (comma/newline-separated Discord, Slack, Feishu, DingTalk, Bark, or generic URLs) or `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`.
   - **Email (SMTP)**: Secrets `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `TO_EMAILS` and Variables `SMTP_PORT`, `SMTP_SECURITY`.
   - **GitHub Pages + RSS**: Set Variables `ENABLE_PAGES=true` and `PUBLISH_ARCHIVE=true`, then enable **Settings → Pages → Source: GitHub Actions**.
4. Open **Actions → TechPulse → Run workflow** (`weekly` or `monitor`). Read reports right inside the **Job Summary**, download Artifacts, or subscribe via your Pages `feed.xml`.

See [docs/github-actions.md](docs/github-actions.md) and [docs/providers.md](docs/providers.md) for full details.

### Option B: Local CLI / Self-Hosted

Requires **Python 3.11+**:

```sh
git clone https://github.com/UnC1ear/TechPulse.git
cd TechPulse
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# PowerShell: .venv\Scripts\Activate.ps1
pip install -e .
cp .env.example .env
```

Validate your setup, preview locally, and generate the static reader + RSS feeds:

```sh
# 1. Check config, LLM, SMTP, and webhook settings
techpulse doctor

# 2. Preview without sending notifications or modifying state
techpulse weekly --dry-run --mock-llm
techpulse monitor --dry-run --mock-llm

# 3. Run for real (archive-only if SMTP_HOST and WEBHOOK_URLS are unset)
techpulse weekly
techpulse monitor --watch --interval 300

# 4. Build static archive site & RSS 2.0 feeds into ./site
techpulse site --include-examples --output-dir site
```

> Prefer module invocation without installing? Replace `techpulse` with `python -m src.cli` (or run `python -m src.main` / `python -m src.ai_monitor` directly).

---

## Supported LLMs & Delivery Channels

| Category | Supported Options | Configuration |
| :--- | :--- | :--- |
| **LLM Providers** | Google Gemini, DeepSeek, OpenAI, OpenRouter, Ollama / vLLM, or no-LLM fallback | `LLM_PROVIDER`, `GEMINI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL` |
| **Webhooks & Chat** | Discord, Slack, Feishu / Lark, DingTalk, Telegram Bot, Bark, Generic JSON | `WEBHOOK_URLS`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` |
| **Email (SMTP)** | QQ Mail, Gmail, Resend, Fastmail, any SSL/STARTTLS SMTP server | `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `TO_EMAILS` |
| **Web & Feeds** | Static HTML reader (dark/light + search) + RSS 2.0 (`feed.xml`, `weekly.xml`, `ai-news.xml`) | `techpulse site` / GitHub Pages workflow |

Copy-paste presets are available in [.env.example](.env.example) and [docs/providers.md](docs/providers.md).

---

## Documentation & Community

- [docs/providers.md](docs/providers.md) — LLM, SMTP, and Webhook/Telegram setup recipes
- [docs/github-actions.md](docs/github-actions.md) — Zero-server Actions, Job Summary, `actions-state`, and GitHub Pages + RSS
- [docs/deployment.md](docs/deployment.md) — Self-hosting with `techpulse` CLI, cron, systemd, and optional RSSHub
- [docs/launch-kit.md](docs/launch-kit.md) — Repo metadata, Topics, Social Preview, and release announcement templates
- [GLOSSARY.md](GLOSSARY.md) — Domain terminology
- [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [CHANGELOG.md](CHANGELOG.md)

---

## Verification

```sh
python -m unittest discover -s tests -v
```

Unit tests cover pipeline orchestration, source parsers, schema validation, webhook payload formatting, static site/RSS generation, and CLI checks using mocked HTTP, LLM, and SMTP responses.

## License

Source code is licensed under **AGPL-3.0-only** ([LICENSE](LICENSE)). Third-party dependencies and collected public content retain their respective licenses and rights.
