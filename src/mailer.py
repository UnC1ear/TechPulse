# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr
from src.config import RuntimeConfig
from src.utils import sanitize_header_value

logger = logging.getLogger(__name__)


def send_email(cfg: RuntimeConfig, subject: str, html_body: str, plain_body: str,
               sender_name: str = "TechPulse") -> None:
    """Send via optional SMTP; an unset host means archive-only operation."""
    if not cfg.smtp_host:
        logger.info("SMTP_HOST 未配置，跳过邮件发送")
        return
    if not cfg.smtp_from or not cfg.to_emails:
        raise ValueError("SMTP_FROM and TO_EMAILS are required when SMTP_HOST is configured")
    safe_sender = sanitize_header_value(sender_name)
    safe_from = sanitize_header_value(cfg.smtp_from)
    safe_to = [sanitize_header_value(e) for e in cfg.to_emails if sanitize_header_value(e)]
    safe_subject = sanitize_header_value(subject)
    if not safe_from or not safe_to:
        raise ValueError("Invalid SMTP_FROM or TO_EMAILS address")
    msg = EmailMessage()
    msg["From"] = formataddr((safe_sender, safe_from))
    msg["To"] = ", ".join(safe_to)
    msg["Subject"] = safe_subject
    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")
    context = ssl.create_default_context()
    if cfg.smtp_security == "ssl":
        connection = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=30, context=context)
    else:
        connection = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=30)
    with connection as server:
        if cfg.smtp_security == "starttls":
            server.starttls(context=context)
        if cfg.smtp_username:
            server.login(cfg.smtp_username, cfg.smtp_password)
        server.send_message(msg)
    logger.info("邮件发送成功")
