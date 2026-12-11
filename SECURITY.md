# Security Policy

## Reporting a Vulnerability

If you discover a security issue (such as credential leakage, XSS in generated HTML/RSS, or unsafe workflow permissions), please **do not** disclose it in a public GitHub Issue before coordination.

Instead:
- Open a private security advisory via **Security → Advisories → Report a vulnerability** on GitHub (`https://github.com/UnC1ear/TechPulse/security/advisories/new`).
- Provide reproduction steps, affected files, and potential impact.

## Secret Handling Practices

- Keep all API keys, SMTP passwords, Bilibili cookies, Telegram tokens, and Webhook URLs in **GitHub Repository Secrets** (not Variables) or a local `.env` file excluded by `.gitignore`.
- Never publish `state/` or `archive/` if you monitor private/internal sources; in GitHub Actions, `archive/` is only persisted to `actions-state` when `PUBLISH_ARCHIVE=true`.
- TechPulse automatically redacts `RSSHUB_ACCESS_KEY`, `TELEGRAM_BOT_TOKEN`, `WEBHOOK_URLS`, and query tokens (`access_token=`, `key=`, `token=`) from error messages and `techpulse doctor` output.
