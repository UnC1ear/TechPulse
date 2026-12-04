# 部署

不想维护服务器时，可使用 [GitHub Actions 部署](github-actions.md)。

将整个项目目录复制到服务器，例如 `/opt/tech-pulse`，创建虚拟环境、安装 requirements.txt，并配置 `.env`。所有命令应在项目根目录运行。无需 QQ、NapCat 或其他机器人服务。

## Linux cron

下面示例每 15 分钟检查资讯、每周六 01:00 生成周报。后者在 UTC 服务器上对应北京时间周六 09:00；如果服务器使用其他时区，请调整时间。

```cron
*/15 * * * * cd /opt/tech-pulse && /usr/bin/flock -n /opt/tech-pulse/.monitor.lock .venv/bin/python -m src.ai_monitor >> monitor.log 2>&1
0 1 * * 6 cd /opt/tech-pulse && /usr/bin/flock -n /opt/tech-pulse/.weekly.lock .venv/bin/python -m src.main >> weekly.log 2>&1
```

也可运行 `python -m src.ai_monitor --watch` 交由自己的服务管理器托管；同一实例不要同时启用 cron 与 watch。备份 `state/` 可保留去重历史，归档在 `archive/`。

## 可选 RSSHub

已有 RSSHub 服务时设置 `RSSHUB_BASE_URL`，需要访问密钥时设置 `RSSHUB_ACCESS_KEY`。信源公共镜像在 `config.yaml` 配置。RSSHub 自身的 X 凭据和网络环境由该服务独立管理。

## 独立 Git 仓库

本目录不包含父仓库的 Git 历史。需要公开发布时，将本目录复制到目标位置后初始化仓库，检查 `.env`、`state/` 和 `archive/` 未被纳入版本控制，再推送到自己的远程仓库。
