# Providers & Delivery Channels Guide

TechPulse works out of the box with zero external keys (archive-only mode + deterministic fallback). Add any combination of LLMs, SMTP providers, and Webhook/Chat channels below.

---

## 1. LLM Providers

### Google Gemini (Native SDK — Default)

Best if you use Google AI Studio or Gemini API keys. Supports automatic model fallback configured under `llm.fallback_models` in `config.yaml`.

```dotenv
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-gemini-api-key
# Optional: override config.yaml default_model
GEMINI_MODEL=gemini-3.8-flash
```

**GitHub Actions**: Set Secret `GEMINI_API_KEY` and optional Variable `GEMINI_MODEL`.

---

### DeepSeek (OpenAI-Compatible)

```dotenv
LLM_PROVIDER=openai
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_API_KEY=your-deepseek-api-key
OPENAI_MODEL=deepseek-flash
```

> TechPulse appends `/chat/completions` automatically. Check [DeepSeek API Docs](https://api-docs.deepseek.com/) for currently enabled model IDs on your account (e.g. `deepseek-flash` or `deepseek-chat`).

**GitHub Actions**: Set Variables `LLM_PROVIDER=openai`, `OPENAI_BASE_URL=https://api.deepseek.com`, `OPENAI_MODEL=deepseek-flash`, and Secret `OPENAI_API_KEY`.

---

### OpenAI / OpenRouter / Groq / Together

Any OpenAI-compatible Chat Completions endpoint works:

```dotenv
# OpenAI
LLM_PROVIDER=openai
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o-mini

# OpenRouter
LLM_PROVIDER=openai
OPENAI_BASE_URL=https://openrouter.ai/api/v1
OPENAI_API_KEY=sk-or-...
OPENAI_MODEL=deepseek/deepseek-chat
```

---

### Local Models (Ollama / vLLM / LM Studio)

Local servers without authentication can leave `OPENAI_API_KEY` empty:

```dotenv
LLM_PROVIDER=openai
OPENAI_BASE_URL=http://localhost:11434/v1
OPENAI_API_KEY=
OPENAI_MODEL=qwen2.5:14b
```

---

## 2. Webhook & Chat Notifications

Set `WEBHOOK_URLS` to one or more URLs separated by commas or newlines. TechPulse automatically detects the target platform from each URL and formats a native payload.

| Platform | URL Pattern | Notes |
| :--- | :--- | :--- |
| **Discord** | `https://discord.com/api/webhooks/<id>/<token>` | Rich embed with Top Picks / Lab updates |
| **Slack** | `https://hooks.slack.com/services/...` | Block Kit sections with clickable links |
| **Feishu / Lark** | `https://open.feishu.cn/open-apis/bot/v2/hook/<id>` | Interactive Markdown card |
| **DingTalk** | `https://oapi.dingtalk.com/robot/send?access_token=<token>` | Markdown robot card (ensure keyword/IP rule matches `TechPulse` if enabled) |
| **Bark (iOS)** | `https://api.day.app/<device_key>` | Mobile push notification with optional `SITE_BASE_URL` jump link |
| **Generic JSON** | Any other `https://...` endpoint | Sends `{"event", "title", "overview", "items", "markdown", "report_url"}` |

### Telegram Bot

Set both variables together:

```dotenv
TELEGRAM_BOT_TOKEN=123456789:ABCdef...
TELEGRAM_CHAT_ID=-1001234567890
```

**GitHub Actions**: Put `WEBHOOK_URLS`, `TELEGRAM_BOT_TOKEN`, and `TELEGRAM_CHAT_ID` inside **Repository Secrets** (never Variables, because webhook URLs contain bearer tokens).

---

## 3. SMTP Email Providers

Leave `SMTP_HOST` empty to disable email completely.

| Provider | `SMTP_HOST` | `SMTP_PORT` | `SMTP_SECURITY` | Credentials |
| :--- | :--- | :---: | :---: | :--- |
| **QQ Mail** | `smtp.qq.com` | `465` | `ssl` | Full QQ address + 16-char POP3/SMTP auth code |
| **Gmail** | `smtp.gmail.com` | `465` | `ssl` | Gmail address + 16-char App Password |
| **Resend** | `smtp.resend.com` | `465` | `ssl` | `SMTP_USERNAME=resend`, `SMTP_PASSWORD=re_...`, verified `SMTP_FROM` |
| **Outlook / M365** | `smtp.office365.com` | `587` | `starttls` | Account email + password / app password |
| **163 / NetEase** | `smtp.163.com` | `465` | `ssl` | Full address + client authorization code |

Validate your full configuration at any time with:

```sh
techpulse doctor --live
```
