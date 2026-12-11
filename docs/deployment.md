# Self-Hosting & Deployment Guide

If you prefer zero server maintenance, use the built-in [GitHub Actions setup](github-actions.md). Otherwise, TechPulse runs cleanly on any Linux/macOS/Windows machine with **Python 3.11+**.

---

## 1. Installation

```sh
git clone https://github.com/UnC1ear/TechPulse.git
cd TechPulse
python -m venv .venv
source .venv/bin/activate  # PowerShell: .venv\Scripts\Activate.ps1
pip install -e .
cp .env.example .env
```

Edit `.env` for your LLM/delivery preferences and `config.yaml` for channels, repos, and labs. Then verify everything before scheduling:

```sh
techpulse doctor --live
```

---

## 2. Running Modes

### Cron (Recommended for Servers)

Example crontab running the 10-lab AI monitor every 15 minutes and the weekly digest every Saturday at `09:00` Beijing Time (`01:00 UTC`):

```cron
*/15 * * * * cd /opt/tech-pulse && /usr/bin/flock -n /opt/tech-pulse/.monitor.lock .venv/bin/techpulse monitor >> monitor.log 2>&1
0 1 * * 6 cd /opt/tech-pulse && /usr/bin/flock -n /opt/tech-pulse/.weekly.lock .venv/bin/techpulse weekly >> weekly.log 2>&1
```

### Continuous Watch Mode (`systemd` / Supervisor)

For continuous polling without cron, run:

```sh
techpulse monitor --watch --interval 300
```

> Do not run both `--watch` and a `monitor` cron job against the same `state/` directory simultaneously.

---

## 3. Static Reader & RSS Hosting

Generate or refresh static HTML pages and RSS 2.0 feeds (`feed.xml`, `weekly.xml`, `ai-news.xml`) after collection:

```sh
techpulse site --archive-dir archive --output-dir site --base-url https://pulse.example.com
```

Serve `./site` with Nginx, Caddy, Cloudflare Pages, or any static web server.

---

## 4. Optional Self-Hosted RSSHub

X/Twitter monitoring and Bilibili anti-bot fallback use the public RSSHub mirrors listed in `config.yaml` by default. If you operate a private RSSHub instance, set:

```dotenv
RSSHUB_BASE_URL=https://rsshub.example.com
RSSHUB_ACCESS_KEY=your-access-key
```

TechPulse automatically prioritizes `RSSHUB_BASE_URL`, attaches `?key=...` only when querying your own instance, and redacts the key from logs and error messages.
