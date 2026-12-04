# TechPulse

独立运行的技术情报采集工具：生成每周技术周报，并持续监控 AI 厂商的新动态。支持 Gemini、OpenAI 兼容模型服务、可选 SMTP 邮件和 Markdown 归档。

## 功能

- 周报：GitHub Trending / Search / Releases、YouTube RSS 与尽力字幕抓取、Bilibili 动态与热门内容。
- 快讯：AI 厂商官网、X、GitHub 和 Hugging Face；摘要与重要度分级、去重、首次静默建档。
- 模型调用失败时退回基础汇总或原文快讯；单个信源失败不会阻断其他信源。
- 邮件可选，不配置 SMTP 也能生成报告与归档。

## 快速开始

需要 Python 3.11+。在本目录执行：

```sh
python -m venv .venv
# Linux/macOS: source .venv/bin/activate
# PowerShell: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

将 `.env.example` 复制为 `.env`，填写需要的配置。编辑 `config.yaml` 选择信源、频道、关注领域和采集数量。

```sh
# 预览；仍然采集网络信源，但不调用 AI、不发邮件、不写入去重状态
python -m src.main --dry-run --mock-llm
python -m src.ai_monitor --dry-run --mock-llm

# 正式运行（不设置 SMTP_HOST 时只归档）
python -m src.main
python -m src.ai_monitor
# 持续监控，默认每 300 秒轮询，可用 --interval 修改
python -m src.ai_monitor --watch
```

快讯首次运行默认静默建立历史基线，不生成历史快讯；使用 `--force-send` 可跳过该保护。预览位于 `preview/`，报告位于 `archive/`，去重记录位于 `state/`。`--no-state-update` 同时禁止更新状态和归档。

## 选择 AI 服务

Gemini 使用原生 Google SDK：

```dotenv
LLM_PROVIDER=gemini
GEMINI_API_KEY=your-key
GEMINI_MODEL=your-available-model
```

OpenAI 兼容服务使用 Chat Completions 接口：

```dotenv
LLM_PROVIDER=openai
OPENAI_BASE_URL=https://your-provider.example/v1
OPENAI_API_KEY=your-key
OPENAI_MODEL=your-model
```

`OPENAI_BASE_URL` 必须包含服务要求的 API 前缀，程序会追加 `/chat/completions`。本地免鉴权服务可留空 Key。周报和快讯共用所选服务；兼容模式在提示中提供 JSON Schema，并对响应进行 Pydantic 校验，不要求服务支持 `response_format`。无效 JSON、缺失字段或调用失败会触发基础汇总回退。不同厂商的接口与模型能力仍需实际验证。

Gemini 模型及回退列表在 `config.yaml` 配置，`GEMINI_MODEL` 可覆盖首选模型；这些模型名仅为默认配置，不保证你的账号可用。OpenAI 兼容模式只调用 `OPENAI_MODEL`，不会套用 Gemini 的回退模型列表。

### DeepSeek

DeepSeek 使用上面的 OpenAI 兼容模式，本地 `.env` 示例：

```dotenv
LLM_PROVIDER=openai
OPENAI_BASE_URL=https://api.deepseek.com
OPENAI_API_KEY=your-deepseek-api-key
OPENAI_MODEL=deepseek-flash
```

程序会自动追加 `/chat/completions`。模型名以 [DeepSeek 官方文档](https://api-docs.deepseek.com/)及账号可用模型为准；此配置尚未使用真实密钥实测。GitHub Actions 用户请按 [DeepSeek 配置示例](docs/github-actions.md#deepseek-配置示例) 设置 Variables 和 Secrets，云端不会读取本机 `.env`。

## 邮件

设置 `SMTP_HOST`、`SMTP_PORT`、`SMTP_SECURITY`（`ssl` / `starttls` / `none`）、`SMTP_USERNAME`、`SMTP_PASSWORD`、`SMTP_FROM` 和 `TO_EMAILS`（逗号分隔）。未指定发件人时使用用户名，未指定收件人时发给自己。无认证的本地 SMTP 可留空用户名。

例如 QQ 邮箱可设置 `SMTP_HOST=smtp.qq.com`、端口 `465`、安全模式 `ssl`，用户名填邮箱，密码填 SMTP 授权码。其他邮件服务按其要求配置。配置了 SMTP 但投递失败时，程序报错并保留未更新状态，便于修复后重试。

## GitHub Actions（无需服务器）

支持每周六北京时间 09:17 自动生成周报、每小时第 23 分钟采集 AI 快讯，也可在 Actions → TechPulse → Run workflow 手动选择 `weekly` 或 `monitor`。勾选 `preview` 可预览，不调用 AI、不发邮件、不更新状态。

首次使用请按 [GitHub Actions 配置说明](docs/github-actions.md) 设置 Secrets 和 Variables。报告保留为 Actions artifacts，去重状态自动保存在 `actions-state` 分支。

## 网络与部署

项目没有海外服务器的硬性要求，但运行机器需要访问所启用的官网、平台 API 和模型 API。RSSHub 可承担部分 X 抓取，不会代理所有官网和模型调用。公共镜像、字幕和网页解析均可能限流或失效，降级不保证覆盖全部资讯。

详见 [部署说明](docs/deployment.md)。不要提交 `.env`、运行状态或个人历史归档。

## 验证

```sh
python -m unittest discover -s tests -v
```

测试通过模拟信源、模型和 SMTP 验证逻辑，不代表外部服务的实时可用性。

## 许可证

项目源码以 **AGPL-3.0-only** 发布，全文见 [LICENSE](LICENSE)。第三方依赖及采集内容保留各自的许可和权利，不因本项目许可证而改变。
