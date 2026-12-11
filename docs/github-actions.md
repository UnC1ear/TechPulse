# GitHub Actions Zero-Server Deployment

Run TechPulse without maintaining a server. Once pushed or forked, enable **Actions** on your repository so scheduled workflows run automatically:

- **Weekly Tech Digest**: Saturdays at `01:17 UTC` (`09:17 CST`, Beijing Time)
- **10-Lab AI Monitor**: Every hour at minute `:23`
- **Manual Run**: **Actions → TechPulse → Run workflow** (`weekly` or `monitor`, with optional `preview` mode)

---

## 1. Configure Secrets & Variables

Open **Settings → Secrets and variables → Actions** and configure only what you need (Secrets hold sensitive keys/URLs; Variables hold non-sensitive options).

| Kind | Name | Description |
| :--- | :--- | :--- |
| Variable | `LLM_PROVIDER` | `gemini` (default) or `openai` (for DeepSeek, OpenAI, OpenRouter, etc.) |
| Secret | `GEMINI_API_KEY` | Google AI Studio / Gemini API key |
| Variable | `GEMINI_MODEL` | Optional override for `config.yaml` default model |
| Secret | `OPENAI_API_KEY` | API key for any OpenAI-compatible provider |
| Variable | `OPENAI_BASE_URL` | Provider API prefix (e.g. `https://api.deepseek.com` or `https://api.openai.com/v1`) |
| Variable | `OPENAI_MODEL` | Model name for OpenAI-compatible mode (e.g. `deepseek-flash`, `gpt-4o-mini`) |
| Secret | `WEBHOOK_URLS` | Optional comma/newline-separated Discord, Slack, Feishu, DingTalk, Bark, or JSON URLs |
| Secret | `TELEGRAM_BOT_TOKEN` | Optional Telegram Bot token |
| Secret | `TELEGRAM_CHAT_ID` | Optional Telegram target chat/channel ID |
| Secret | `SMTP_HOST`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `TO_EMAILS` | Optional SMTP email settings (comma-separated recipients) |
| Variable | `SMTP_PORT`, `SMTP_SECURITY` | Defaults: `465` / `ssl` (`587` / `starttls` for STARTTLS) |
| Variable | `ENABLE_PAGES` | Set to `true` to auto-deploy the GitHub Pages + RSS reader after each run |
| Variable | `PUBLISH_ARCHIVE` | Set to `true` to sync `archive/` Markdown reports to `actions-state` for GitHub Pages |
| Variable | `SITE_BASE_URL` | Optional public Pages URL (e.g. `https://<user>.github.io/TechPulse`) for links inside webhooks |
| Secret | `BILIBILI_COOKIE`, `X_BEARER_TOKEN` | Optional source enhancers |
| Variable | `RSSHUB_BASE_URL` | Optional self-hosted RSSHub base URL |
| Secret | `RSSHUB_ACCESS_KEY` | Optional self-hosted RSSHub access key |

> `GITHUB_TOKEN` is injected automatically by GitHub Actions. Without an LLM key, TechPulse still works using deterministic fallback summaries.

---

## 2. DeepSeek Quick Preset (GitHub Actions)

| Kind | Name | Value |
| :--- | :--- | :--- |
| Variable | `LLM_PROVIDER` | `openai` |
| Variable | `OPENAI_BASE_URL` | `https://api.deepseek.com` |
| Variable | `OPENAI_MODEL` | `deepseek-flash` |
| Secret | `OPENAI_API_KEY` | Your DeepSeek API key |

> Do not append `/chat/completions` to `OPENAI_BASE_URL` — TechPulse adds it automatically. After configuring, run **Actions → TechPulse → Run workflow → `weekly`** (with `preview` unchecked) and inspect the **Job Summary** and `Collect` logs to confirm model output.

---

## 3. Reading Reports: Job Summary, Artifacts & GitHub Pages

1. **Job Summary (Instant Preview)**: Every `weekly` and `monitor` run (including `preview: true`) appends the full rendered Markdown report directly to the workflow run summary page — no zip download required.
2. **Artifacts**: Full HTML and Markdown outputs under `archive/` or `preview/` are uploaded as workflow artifacts and retained for 30 days.
3. **GitHub Pages + RSS 2.0 (Optional Live Reader)**:
   - Open **Settings → Pages** and set **Source** to **GitHub Actions**.
   - Add Repository Variables `ENABLE_PAGES=true` and `PUBLISH_ARCHIVE=true` (plus `SITE_BASE_URL=https://<your-username>.github.io/<repo-name>` if you want clickable links inside Discord/Slack/Telegram alerts).
   - Run **Actions → Pages & RSS → Run workflow** once to publish immediately (even before your first live archive, bundled sample reports appear if `--include-examples` is used). Your reader site will serve `index.html`, `feed.xml`, `weekly.xml`, and `ai-news.xml`.

---

## 4. Durable State Branch (`actions-state`)

- Successful non-preview runs commit deduplication files (`state/`) to an orphan `actions-state` branch so seen items are not re-sent across scheduled runs.
- `archive/` reports are synced to `actions-state` **only** when `PUBLISH_ARCHIVE=true`.
- Ensure **Settings → Actions → General → Workflow permissions** allows **Read and write permissions** (`contents: write`).
- Note that GitHub may pause scheduled workflows in public repositories after 60 days without repo commits; running manually or pushing a commit reactivates them.
