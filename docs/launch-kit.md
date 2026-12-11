# TechPulse Visibility & Launch Kit

Ready-to-use GitHub repository metadata, Social Preview guidance, and community launch posts for promoting **UnC1ear/TechPulse**.

---

## 1. GitHub Repository Settings (5-Minute Checklist)

1. **Repository Description** (paste in GitHub Repo → *About* gear icon):
   > `Automated Weekly Tech Digest & 10-Lab AI Radar (Claude, Gemini, OpenAI, Grok, DeepSeek, Qwen, Kimi, GLM, Seed, MiniMax) — zero-server GitHub Actions, RSS, Pages, Email & Webhooks.`
2. **Website**:
   > Enable GitHub Pages (`Settings → Pages → Source: GitHub Actions`), run `Pages & RSS`, and set Website to `https://unc1ear.github.io/TechPulse/`.
3. **GitHub Topics** (add 10–15 tags):
   `ai-news` `tech-digest` `github-actions` `rss` `llm` `gemini` `deepseek` `openai` `anthropic` `qwen` `automation` `python` `webhook` `newsletter` `monitoring`
4. **Social Preview (Open Graph Image)**:
   Upload `docs/assets/social-preview.png` (1280×640) under **Settings → General → Social preview → Edit → Upload an image**.
5. **Release Tag**:
   Create GitHub Release `v0.2.0` pointing to `main` with `CHANGELOG.md` notes so GitHub Surfaces the project in Release feeds and watchers.

---

## 2. Launch Post Templates

### A. 阮一峰《科技爱好者周刊》（GitHub Discussion / Issue 投稿）

```markdown
**项目名称**：TechPulse（技术脉搏）
**项目地址**：https://github.com/UnC1ear/TechPulse
**许可证**：AGPL-3.0

**一句话介绍**：零服务器成本的自动化技术周报与海内外 10 大 AI 厂商实时监控雷达。

**项目亮点**：
- 同时监控海外 4 家（Claude、Gemini、OpenAI、Grok）与中国 6 家（DeepSeek、Qwen、Kimi、智谱 GLM、字节 Seed、MiniMax）一线 AI 厂商的官网、X、GitHub 与 HuggingFace，自动过滤 GGUF/AWQ 等量化派生仓库防刷屏；
- 每周六自动聚合 GitHub Trending / Search / Release、YouTube 技术频道与 B 站科技区动态，使用 Gemini 或 DeepSeek / Ollama 等兼容接口提炼中文结构化周报；
- 纯 GitHub Actions 即可托管，支持 Job Summary 直接阅读、一键生成 GitHub Pages 静态归档与 RSS 2.0 订阅源，以及邮件、Discord、Slack、飞书、钉钉、Telegram、Bark 推送。
```

---

### B. V2EX（分享创造节点）

**标题**：`开源了一个零服务器成本的「技术周报 + 中外 10 大 AI 厂商实时雷达」：支持 GitHub Pages / RSS / DeepSeek / 飞书钉钉推送`

**正文**：
```markdown
平时追 AI 和开源生态总觉得信息太碎片：GitHub Trending、YouTube、B 站各看各的，海外看 Anthropic/OpenAI/Gemini，国内还得盯 DeepSeek、Qwen、Kimi、智谱 GLM、字节 Seed 和 MiniMax。很多现成聚合器要么只覆盖英文信源，要么把原始 RSS 堆在一起看不过来。

于是把自用的情报工具整理成了完全独立开源的 **TechPulse**（AGPL-3.0）：

### 核心能力
1. **10 大 AI 厂商统一雷达**：覆盖海内外 10 家头部实验室的官网博客、X、GitHub 组织和 HuggingFace（正则自动过滤 GGUF/AWQ/FP8 等量化派生模型刷屏），个人核心成员 X 账号还会自动降噪闲聊推文。
2. **每周技术周报**：聚合 GitHub（多语言 Trending + Search + Watch 仓库 Release + README）、YouTube（RSS + 尽力字幕）与 B 站（UP 主 + 科技区榜单），跨平台合并同类热点并输出结构化中文分析。
3. **免服务器零成本托管**：Fork 后开启 GitHub Actions 即可定时跑：
   - 运行页 **Job Summary** 直接看完整 Markdown 报告；
   - 支持一键部署 **GitHub Pages** 静态阅读站（含深浅色主题和关键词搜索）及 `feed.xml` / `weekly.xml` / `ai-news.xml` RSS 订阅；
   - 去重状态持久化在 `actions-state` 分支。
4. **自带模型 & 多渠道送达**：原生支持 Gemini，也兼容 DeepSeek / OpenAI / OpenRouter / 本地 Ollama；无 Key 也能退回确定性摘要。推送支持可选 SMTP 邮件、Discord、Slack、飞书、钉钉、Telegram、Bark 和通用 Webhook。

项目地址：https://github.com/UnC1ear/TechPulse
内置了 `techpulse doctor` 配置体检和静态示例预览，欢迎 Fork 自用或提 PR 补充信源！
```

---

### C. Linux.do（开发调优 / 资源荟萃）

**标题**：`[开源] TechPulse：白嫖 GitHub Actions 跑海内外 10 大 AI 厂商监控 + 每周技术周报（支持 DeepSeek / RSS / Pages / 飞书钉钉 TG）`

**正文**：
- 强调 `0` 服务器成本：`GitHub Actions` + `actions-state` 持久化 + `Job Summary` + `GitHub Pages` + `RSS 2.0`；
- 强调国内友好：原生涵盖 DeepSeek、Qwen、Kimi、智谱 GLM、字节 Seed、MiniMax 和 B 站，支持 DeepSeek API、本地 Ollama，以及飞书、钉钉、Bark、Telegram 推送；
- 贴出 `techpulse doctor` 与 `techpulse site --include-examples` 三步体验命令和仓库地址 `https://github.com/UnC1ear/TechPulse`。

---

### D. Hacker News (`Show HN`)

**Title**: `Show HN: TechPulse – Zero-server weekly tech digest and 10-lab AI radar on GitHub Actions`

**Text**:
```text
Hi HN, I built TechPulse to replace scattered RSS feeds and manual checks across Western and Chinese AI labs.

What it does:
- AI Lab Monitor: tracks official blogs, X, GitHub orgs, and Hugging Face across 10 labs (Anthropic, Google DeepMind, OpenAI, xAI, DeepSeek, Qwen, Kimi, Zhipu GLM, ByteDance Seed, MiniMax), automatically filtering noisy GGUF/AWQ/FP8 derivative repos.
- Weekly Digest: synthesizes GitHub Trending/Search/Releases, YouTube RSS/transcripts, and Bilibili tech feeds into a single structured report.
- Zero-server by default: runs on GitHub Actions using an orphan `actions-state` branch for deduplication, writes reports into the workflow Job Summary, and optionally publishes a static reader + RSS 2.0 feeds to GitHub Pages.
- BYO LLM & delivery: supports native Google Gemini or any OpenAI-compatible endpoint (DeepSeek, OpenAI, OpenRouter, Ollama), with deterministic fallbacks when no LLM is configured. Delivers via RSS, SMTP, Discord, Slack, Feishu, DingTalk, Telegram, or Bark.

Repo (AGPL-3.0): https://github.com/UnC1ear/TechPulse
Feedback on additional primary sources or parser resilience is very welcome!
```

---

### E. Reddit (`r/selfhosted` / `r/LocalLLaMA`)

**Title**: `I open-sourced TechPulse: self-hosted (or zero-server GitHub Actions) weekly tech digest + real-time tracker for 10 US & Chinese AI labs, with RSS, Pages & Webhooks`

Highlight:
- Local/privacy option: works with `Ollama` (`OPENAI_BASE_URL=http://localhost:11434/v1`, no API key required) or zero-LLM archive-only mode.
- Out-of-the-box `techpulse doctor` and `techpulse site` for self-hosted Nginx/Caddy + RSS readers.

---

### F. X / Twitter Thread (EN + ZH)

**English**:
> Tired of missing releases across US & Chinese AI labs?
> I open-sourced **TechPulse** — an automated Weekly Tech Digest & 10-Lab AI Radar (Claude, Gemini, OpenAI, Grok, DeepSeek, Qwen, Kimi, GLM, Seed, MiniMax).
>
> - Zero-server GitHub Actions + Job Summary
> - Auto-built GitHub Pages reader + RSS 2.0
> - BYO LLM (Gemini, DeepSeek, OpenAI, Ollama)
> - Discord, Slack, Telegram, Feishu, DingTalk, Email
>
> Repo: https://github.com/UnC1ear/TechPulse

**中文**：
> 把自用的「每周技术前沿周报 + 海内外 10 大 AI 厂商实时监控」开源了！
> 一套流水线覆盖 Claude / Gemini / OpenAI / Grok + DeepSeek / Qwen / Kimi / 智谱 GLM / 字节 Seed / MiniMax，加上 GitHub / YouTube / B 站每周精粹。
> 支持零服务器 GitHub Actions、静态阅读站 + RSS、DeepSeek/Gemini/Ollama，以及飞书/钉钉/Discord/Telegram/邮件推送。
> https://github.com/UnC1ear/TechPulse

---

## 3. Curated Awesome Lists (PR Targets)

- `awesome-selfhosted` (Feed Readers / Newsletters or Automation section)
- `awesome-ai-agents` / `awesome-llm-apps`
- `awesome-rss` (RSS generators & monitors)
- `awesome-github-actions` (Creative GitHub Actions workflows)
