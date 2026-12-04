# GitHub Actions 部署

无需常驻服务器。上传仓库后，默认分支上的 TechPulse 工作流按计划运行；fork 后如 Actions 提示禁用，先手动启用。

## 配置

进入 Settings → Secrets and variables → Actions。Secrets 保存敏感值，Variables 保存普通配置，均使用下面的精确名称。

| 类型 | 名称 | 用途 |
| --- | --- | --- |
| Variable | LLM_PROVIDER | gemini（默认）或 openai |
| Secret | GEMINI_API_KEY | Gemini 密钥 |
| Variable | GEMINI_MODEL | 可选，覆盖 config.yaml 模型 |
| Secret | OPENAI_API_KEY | OpenAI 兼容服务密钥 |
| Variable | OPENAI_BASE_URL、OPENAI_MODEL | 兼容服务地址（按厂商要求填写 API 前缀）和模型 |
| Secret | SMTP_HOST、SMTP_USERNAME、SMTP_PASSWORD、SMTP_FROM、TO_EMAILS | 可选邮件配置；收件人逗号分隔，建议明确填写 |
| Variable | SMTP_PORT、SMTP_SECURITY | 默认 465 / ssl；STARTTLS 使用 587 / starttls |
| Secret | BILIBILI_COOKIE、X_BEARER_TOKEN | 可选信源凭据 |
| Variable | RSSHUB_BASE_URL | 可选 RSSHub 地址 |
| Secret | RSSHUB_ACCESS_KEY | 可选 RSSHub 密钥 |

GitHub API 自动使用本次任务的 GITHUB_TOKEN，无需配置个人令牌。不配置模型时使用基础汇总；不配置 SMTP_HOST 时只归档。工作流不会自动读取你本机的 .env。信源及采集范围仍在 config.yaml 修改。

## DeepSeek 配置示例

DeepSeek 可通过 OpenAI 兼容接口接入，无需修改代码。在 Settings → Secrets and variables → Actions 中分别创建：

| 类型 | 名称 | 值 |
| --- | --- | --- |
| Variable | `LLM_PROVIDER` | `openai` |
| Variable | `OPENAI_BASE_URL` | `https://api.deepseek.com` |
| Variable | `OPENAI_MODEL` | `deepseek-flash` |
| Secret | `OPENAI_API_KEY` | 你的 DeepSeek API Key |

`openai` 表示接口协议；这里填的是 DeepSeek 密钥，不是 OpenAI 密钥。当前工作流读取 `OPENAI_API_KEY`，仅添加 `DEEPSEEK_API_KEY` 不会生效。程序自动追加 `/chat/completions`，不要把完整请求路径填入 `OPENAI_BASE_URL`。

上述地址和模型名依据 [DeepSeek 官方文档](https://api-docs.deepseek.com/)（2026-12-04 核对）；也可将模型换为账号可用的 `deepseek-v4-pro`。模型可用性以厂商当前文档和账号权限为准。

配置后进入 Actions → TechPulse → Run workflow，选择 `weekly`，不要勾选 `preview`。预览模式会跳过模型调用。正式运行会更新去重状态、生成归档，并在已配置 SMTP 时发送邮件。查看 Collect 日志和 Artifacts 中的报告，确认模型没有报错或退回基础汇总；工作流显示成功本身不代表模型调用成功。没有新内容时可能不调用模型，首次 `monitor` 静默建档也不适合验证摘要。

此示例说明配置方式，尚未使用你的 DeepSeek 密钥进行实测。密钥只放入 Secrets，不写入仓库文件。

## 运行与报告

Actions → TechPulse → Run workflow，选择默认分支，task 选 weekly 或 monitor。preview 默认关闭；开启时不会调用 AI、发送邮件或修改去重状态。

- 周报：UTC 周六 01:17，即北京时间周六 09:17。
- AI 快讯：每小时第 23 分钟运行一次，不使用常驻 --watch。
- 首次正式快讯静默建立历史基线，因此可能没有报告。之后有新条目才输出。
- 运行详情的 Artifacts 提供本次 archive/ 或 preview/ 下载，保留 30 天；需要长期保留请及时下载。
- Tests 工作流在 push / pull request 时验证模拟测试，不访问真实信源。

## 去重状态与权限

正式采集成功后自动创建或更新 actions-state 分支，仅提交 state/ 中的去重记录。该分支在公开仓库中也公开，不存储模型或邮箱密钥。任务串行执行，防止周报与快讯覆盖状态。失败任务不会发布新状态，便于修复后重试；邮件已发送但状态推送失败时，重试可能重复发送。

需要允许工作流 contents: write，并允许向 actions-state 分支推送；组织策略或分支规则拒绝时，状态保存步骤会明确失败。不要手动删除该分支，否则下次会重新建立去重状态。源码和历史报告不写入此分支。

GitHub 定时任务可能延迟，公开仓库连续 60 天无活动时定时工作流可能被自动禁用，详见 [GitHub 官方说明](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)。Actions 不保证实时到达；外部信源和模型可能限流。fork 或私有仓库请按自己的 Actions 配额调整频率。
