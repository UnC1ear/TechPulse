# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import argparse
import logging
from datetime import datetime
from pathlib import Path

from src.config import PROJECT_ROOT, load_config
from src.fetchers import fetch_bilibili, fetch_github, fetch_youtube
from src.mailer import send_email
from src.models import RawItem, SourceStatus, WeeklyDigestSchema
from src.renderer import render_digest
from src.state import SeenStore
from src.summarizer import summarize_digest
from src.utils import SHANGHAI_TZ

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("weekly_digest")


def _collect_digest_source_ids(digest: WeeklyDigestSchema) -> list[str]:
    ids: list[str] = []
    for item in digest.top_picks:
        ids.extend(item.source_ids)
    for sec in digest.sections:
        for item in sec.items:
            ids.extend(item.source_ids)
    return list(dict.fromkeys(i for i in ids if i))


def _fetch_all_platforms(
    cfg,
    seen_store: SeenStore,
    lookback_days: int,
) -> tuple[list[RawItem], list[SourceStatus]]:
    all_unseen: list[RawItem] = []
    statuses: list[SourceStatus] = []
    fetchers = [
        ("github", fetch_github),
        ("youtube", fetch_youtube),
        ("bilibili", fetch_bilibili),
    ]
    for platform_name, fn in fetchers:
        try:
            raw_items, status = fn(cfg, lookback_days=lookback_days)
        except Exception as exc:
            logger.exception("平台 %s 抓取出现未捕获异常", platform_name)
            raw_items = []
            status = SourceStatus(
                platform=platform_name,  # type: ignore[arg-type]
                status="failed",
                errors=[f"未捕获异常: {exc}"],
            )
        unseen = seen_store.filter_unseen(raw_items)
        status.kept_count = len(unseen)
        statuses.append(status)
        all_unseen.extend(unseen)
        logger.info(
            "[%s] 状态=%s 抓取=%d 去重后=%d",
            platform_name,
            status.status,
            status.fetched_count,
            status.kept_count,
        )
    return all_unseen, statuses


def _deliver_digest(
    cfg,
    digest: WeeklyDigestSchema,
    statuses: list[SourceStatus],
    title: str,
    date_str: str,
    now_cn: datetime,
    html_body: str,
    plain_body: str,
    skip_email: bool,
) -> None:
    subject = f"【{title}】{date_str} · GitHub / YouTube / B站精选"
    if not skip_email:
        send_email(
            cfg,
            subject=subject,
            html_body=html_body,
            plain_body=plain_body,
        )
    else:
        logger.info("已指定 --skip-email，跳过邮件发送")




def _archive_digest(
    seen_store: SeenStore,
    digest: WeeklyDigestSchema,
    all_unseen: list[RawItem],
    markdown_body: str,
    date_str: str,
) -> None:
    archive_dir = PROJECT_ROOT / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    archive_path = archive_dir / f"{date_str}.md"
    archive_path.write_text(markdown_body, encoding="utf-8")
    logger.info("已归档本期周报: %s", archive_path)

    pushed_ids = _collect_digest_source_ids(digest) or [it.id for it in all_unseen]
    seen_store.mark_seen(pushed_ids)
    seen_store.save()
    logger.info("已更新去重记录 (%d 条)", len(pushed_ids))


def run_pipeline(
    dry_run: bool = False,
    skip_email: bool = False,
    no_state_update: bool = False,
    mock_llm: bool = False,
    days_override: int | None = None,
    preview_dir: Path | None = None,
) -> int:
    cfg = load_config()
    now_cn = datetime.now(SHANGHAI_TZ)
    date_str = now_cn.strftime("%Y-%m-%d")

    lookback_days = days_override or int(cfg.digest.get("lookback_days", 7))
    retention_days = int(cfg.digest.get("seen_retention_days", 90))
    title = cfg.digest.get("title", "每周技术前沿周报")
    seen_store = SeenStore(PROJECT_ROOT / "state" / "seen.json", retention_days=retention_days)

    all_unseen, statuses = _fetch_all_platforms(cfg, seen_store, lookback_days)
    digest, model_used, llm_warnings = summarize_digest(all_unseen, cfg, mock_llm=mock_llm)
    html_body, markdown_body, plain_body = render_digest(
        digest=digest,
        statuses=statuses,
        title=title,
        model_used=model_used,
        llm_warnings=llm_warnings,
        now=now_cn,
        runner_label=cfg.runner_label,
    )

    if dry_run:
        out_dir = preview_dir or (PROJECT_ROOT / "preview")
        out_dir.mkdir(parents=True, exist_ok=True)
        html_path = out_dir / f"{date_str}.html"
        md_path = out_dir / f"{date_str}.md"
        html_path.write_text(html_body, encoding="utf-8")
        md_path.write_text(markdown_body, encoding="utf-8")
        logger.info("Dry-run 完成！预览文件已写入:\n  HTML: %s\n  Markdown: %s", html_path, md_path)
        return 0

    _deliver_digest(
        cfg=cfg,
        digest=digest,
        statuses=statuses,
        title=title,
        date_str=date_str,
        now_cn=now_cn,
        html_body=html_body,
        plain_body=plain_body,
        skip_email=skip_email,
    )

    if not no_state_update:
        _archive_digest(seen_store, digest, all_unseen, markdown_body, date_str)

    return 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="每周技术前沿周报抓取与发送工具")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="试运行：仅在 preview/ 目录生成 HTML 和 Markdown 预览，不发邮件、不更新去重状态和归档",
    )
    parser.add_argument(
        "--skip-email",
        action="store_true",
        help="跳过发送邮件，但仍写入 archive/ 和 state/seen.json",
    )
    parser.add_argument(
        "--no-state-update",
        action="store_true",
        help="不更新 state/seen.json 和 archive/",
    )
    parser.add_argument(
        "--mock-llm",
        action="store_true",
        help="不调用模型 API，使用本地规则生成测试摘要",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=None,
        help="覆盖 config.yaml 中的 lookback_days（回溯天数）",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    raise SystemExit(
        run_pipeline(
            dry_run=args.dry_run,
            skip_email=args.skip_email,
            no_state_update=args.no_state_update,
            mock_llm=args.mock_llm,
            days_override=args.days,
        )
    )


if __name__ == "__main__":
    main()
