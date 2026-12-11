<div align="center">
  <img src="docs/assets/banner.svg" alt="TechPulse Banner" width="100%" />

  <p>
    <a href="README.md">English</a> | <strong>简体中文</strong>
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
    <strong>自动化每周技术前沿周报 &amp; 中外 10 大 AI 厂商实时雷达</strong><br />
    聚合 GitHub、YouTube、Bilibili 与 10 家海内外一线 AI 实验室动态，支持自选大模型提炼摘要，并通过 GitHub Pages、RSS、Job Summary、邮件与多平台 Webhook 推送。<br />
    <a href="https://unc1ear.github.io/TechPulse/"><strong>在线阅读站 Demo</strong></a> ·
    <a href="https://unc1ear.github.io/TechPulse/feed.xml"><strong>RSS 全部订阅</strong></a> ·
    <a href="https://unc1ear.github.io/TechPulse/weekly.xml"><strong>技术周报 RSS</strong></a> ·
    <a href="https://unc1ear.github.io/TechPulse/ai-news.xml"><strong>AI 快讯 RSS</strong></a>
  </p>
</div>

---

## 为什么选择 TechPulse？

大多数聚合工具要么只是把原始 RSS 链接堆给你，要么只覆盖英文社区、依赖付费 SaaS。**TechPulse** 是一套面向开发者的开箱即用开源情报流水线：

- **海内外 10 大 AI 厂商统一雷达**：覆盖 **Claude、Gemini、OpenAI、Grok、DeepSeek、Qwen、Kimi、智谱 GLM、字节 Seed、MiniMax** 的官网博客、X/Twitter、GitHub 组织/Release 与 Hugging Face（自动过滤 `GGUF`/`AWQ`/`FP8` 等量化派生刷屏仓库）。
- **跨平台周报深度汇总**：融合 **GitHub**（5 语言 Trending + Search API + 重点仓库 Release + README 摘要）、**YouTube**（RSS + 尽力字幕提取）与 **Bilibili**（精选 UP 主 + 科技区热门 + WBI/RSSHub 自动降级），输出结构化技术解读而非链接列表。
- **无需服务器（GitHub Actions 原生托管）**：支持纯 GitHub Actions 定时运行，运行结果直接呈现在 **Job Summary**，内置 **GitHub Pages + RSS 2.0** 静态阅读站，去重状态持久化在独立的 `actions-state` 分支。
- **自带模型与安全降级**：同时支持原生 **Google Gemini SDK** 与任意 **OpenAI 兼容接口**（**DeepSeek、OpenAI、OpenRouter、Groq、Ollama、vLLM**）。未配置 Key 或遇到限流时自动降级为确定性摘要，绝不丢单。
- **全渠道直达**：除 Markdown 归档与静态网页/RSS（`feed.xml`、`weekly.xml`、`ai-news.xml`）外，还支持可选 SMTP 邮件以及 **Discord、Slack、飞书、钉钉、Telegram、Bark 与自定义 Webhook**。

---

## 效果预览

<table>
  <tr>
    <td width="50%" valign="top">
      <h4 align="center">每周技术前沿周报</h4>
      <a href="examples/weekly-digest-sample.md">
        <img src="docs/assets/preview-weekly.png" alt="每周技术前沿周报预览" width="100%" />
      </a>
      <p align="center"><a href="examples/weekly-digest-sample.md">查看完整 Markdown 示例 →</a></p>
    </td>
    <td width="50%" valign="top">
      <h4 align="center">AI 大厂实时资讯快讯</h4>
      <a href="examples/ai-news-sample.md">
        <img src="docs/assets/preview-ai-alert.png" alt="AI 大厂实时资讯快讯预览" width="100%" />
      </a>
      <p align="center"><a href="examples/ai-news-sample.md">查看完整 Markdown 示例 →</a></p>
    </td>
  </tr>
</table>

---

## 系统架构

```mermaid
flowchart LR
    Trigger["GitHub Actions / CLI / Cron"] --> Weekly["每周技术周报<br/>(src/main.py)"]
    Trigger --> Monitor["10 大厂商 AI 雷达<br/>(src/ai_monitor.py)"]

    Weekly --> SourcesW["GitHub · YouTube · Bilibili"]
    Monitor --> SourcesA["官网博客 · X · GitHub 组织 · HuggingFace"]

    SourcesW --> LLM["摘要引擎<br/>Gemini SDK / OpenAI 兼容接口<br/>(+ 基础汇总回退)"]
    SourcesA --> LLM

    LLM --> Render["HTML & Markdown 渲染"]
    Render --> Archive["Markdown 归档 + SeenStore 去重"]
    Render --> Summary["GitHub Actions Job Summary"]
    Render --> Site["静态阅读站 + RSS 2.0<br/>(src/site_builder.py)"]
    Render --> Mail["可选 SMTP 邮件"]
    Render --> Hooks["Discord · Slack · 飞书 · 钉钉 · Telegram · Bark"]
```

---

## 监控的 10 家一线 AI 厂商

| 区域 | 厂商 | 官网 / 博客 | X / Twitter | GitHub | Hugging Face |
| :--- | :--- | :--- | :--- | :--- | :--- |
| 海外 | **Claude (Anthropic)** | Anthropic News & Engineering | `@AnthropicAI`, `@claudeai`, `@bcherny`, `@alexalbert__` | — | — |
| 海外 | **Gemini (Google DeepMind)** | Gemini Blog & DeepMind Blog | `@GoogleDeepMind`, `@GeminiApp`, `@OfficialLoganK`, `@_mohansolo` | — | — |
| 海外 | **OpenAI** | OpenAI News | `@OpenAI`, `@OpenAIDevs`, `@thsottiaux` | — | — |
| 海外 | **Grok (xAI)** | xAI News | `@xai`, `@grok` | — | — |
| 中国 | **DeepSeek** | DeepSeek News | `@deepseek_ai` | `deepseek-ai` | `deepseek-ai` |
| 中国 | **Qwen（阿里通义）** | Qwen Blog | `@Alibaba_Qwen` | `QwenLM` | `Qwen` |
| 中国 | **Kimi（月之暗面）** | Moonshot AI | `@Kimi_Moonshot` | `MoonshotAI` | `moonshotai` |
| 中国 | **智谱 AI (GLM)** | Z.ai / GLM Releases | `@Zai_org`, `@Zhipu_AI` | `zai-org` | `zai-org` |
| 中国 | **字节 Seed（豆包）** | Seed Blog | `@ByteDance_Seed` | `ByteDance-Seed` | `ByteDance-Seed` |
| 中国 | **MiniMax** | MiniMax News | `@MiniMax__AI` | `MiniMax-AI` | `MiniMaxAI` |

> `config.yaml` 中的 `personal_accounts` 会自动过滤模型判定为 `normal` 的闲聊/招聘推文（仅记已读不推送），`high`/`medium` 动态照常送达；首次运行 `bootstrap_silent: true` 会静默建立历史基线，避免历史旧闻一次性刷屏。

---

## 3 分钟快速上手

### 方式 A：零服务器 GitHub Actions 托管（推荐）

1. **Fork** 本仓库，并在你的仓库中启用 **Actions**。
2. 进入 **Settings → Secrets and variables → Actions** 配置模型（不配也可退回基础汇总）：
   - **Gemini**：添加 Secret `GEMINI_API_KEY`
   - **DeepSeek / OpenAI 兼容接口**：添加 Variable `LLM_PROVIDER=openai`、`OPENAI_BASE_URL=https://api.deepseek.com`、`OPENAI_MODEL=deepseek-flash`，以及 Secret `OPENAI_API_KEY`
3. *（可选）* 添加推送与阅读站：
   - **Webhook / Telegram**：添加 Secret `WEBHOOK_URLS`（支持逗号或换行分隔多个 Discord/Slack/飞书/钉钉/Bark/自定义地址）或 `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID`。
   - **邮件（SMTP）**：配置 Secrets `SMTP_HOST`、`SMTP_USERNAME`、`SMTP_PASSWORD`、`SMTP_FROM`、`TO_EMAILS` 与 Variables `SMTP_PORT`、`SMTP_SECURITY`。
   - **GitHub Pages + RSS**：设置 Variables `ENABLE_PAGES=true` 与 `PUBLISH_ARCHIVE=true`，并在 **Settings → Pages** 将 Source 设为 `GitHub Actions`。
4. 进入 **Actions → TechPulse → Run workflow** 选择 `weekly` 或 `monitor` 运行。报告会直接出现在运行详情页的 **Job Summary** 中，同时保留 Artifacts 并同步发布到 Pages / `feed.xml`。

完整步骤参见 [docs/github-actions.md](docs/github-actions.md) 与 [docs/providers.md](docs/providers.md)。

### 方式 B：本地 CLI / 自建服务器

需要 **Python 3.11+**：

```sh
git clone https://github.com/UnC1ear/TechPulse.git
cd TechPulse
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# PowerShell: .venv\Scripts\Activate.ps1
pip install -e .
cp .env.example .env
```

使用内置体检与静态站命令快速验证：

```sh
# 1. 一键体检配置文件、模型、SMTP 与 Webhook
techpulse doctor

# 2. 本地试运行（不发通知、不调用 LLM、不修改状态）
techpulse weekly --dry-run --mock-llm
techpulse monitor --dry-run --mock-llm

# 3. 正式运行（未配置 SMTP 和 Webhook 时仅归档）
techpulse weekly
techpulse monitor --watch --interval 300

# 4. 生成静态归档阅读站与 RSS 2.0 订阅源到 ./site
techpulse site --include-examples --output-dir site
```

> 若未安装可编辑包，也可直接使用 `python -m src.cli`（或 `python -m src.main` / `python -m src.ai_monitor`）。

---

## 支持的模型与推送渠道

| 类别 | 支持清单 | 关键配置项 |
| :--- | :--- | :--- |
| **LLM 引擎** | Google Gemini、DeepSeek、OpenAI、OpenRouter、Ollama / vLLM、无 Key 确定性回退 | `LLM_PROVIDER`、`GEMINI_API_KEY`、`OPENAI_BASE_URL`、`OPENAI_MODEL` |
| **Webhook 与群聊** | Discord、Slack、飞书 / Lark、钉钉、Telegram Bot、Bark、通用 JSON | `WEBHOOK_URLS`、`TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID` |
| **邮件（SMTP）** | QQ 邮箱、Gmail、Resend、Fastmail 及任意 SSL/STARTTLS SMTP 服务 | `SMTP_HOST`、`SMTP_PORT`、`SMTP_SECURITY`、`SMTP_USERNAME`、`SMTP_PASSWORD`、`TO_EMAILS` |
| **网页与订阅源** | 静态阅读站（深浅主题 + 全文筛选搜索）+ RSS 2.0（`feed.xml` / `weekly.xml` / `ai-news.xml`） | `techpulse site` / GitHub Pages 工作流 |

常见服务商一键复制模板见 [.env.example](.env.example) 与 [docs/providers.md](docs/providers.md)。

---

## 延伸文档与社区

- [docs/providers.md](docs/providers.md) — 主流大模型、SMTP 邮箱与 Webhook/Telegram 配置速查
- [docs/github-actions.md](docs/github-actions.md) — 零服务器 Actions、Job Summary、`actions-state` 与 Pages/RSS 部署
- [docs/deployment.md](docs/deployment.md) — 自建服务器 CLI、Cron、systemd 与私有 RSSHub 指南
- [docs/launch-kit.md](docs/launch-kit.md) — 仓库元数据、Topics、Social Preview 与各平台推广文案模板
- [GLOSSARY.md](GLOSSARY.md) — 领域术语表
- [CONTRIBUTING.md](CONTRIBUTING.md) · [SECURITY.md](SECURITY.md) · [CHANGELOG.md](CHANGELOG.md)

---

## 验证

```sh
python -m unittest discover -s tests -v
```

测试通过模拟信源、模型、SMTP 与 Webhook 验证全部逻辑，不依赖外部网络实时可用性。

## 许可证

本项目源码以 **AGPL-3.0-only** 发布，全文见 [LICENSE](LICENSE)。第三方依赖及采集到的公开内容保留各自的许可与权利。
