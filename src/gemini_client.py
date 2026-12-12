# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import logging
import time
from typing import TypeVar

from pydantic import BaseModel

from src.config import RuntimeConfig

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

TRANSIENT_TOKENS = (
    "500",
    "502",
    "503",
    "504",
    "429",
    "UNAVAILABLE",
    "RESOURCE_EXHAUSTED",
    "HIGH DEMAND",
    "OVERLOADED",
    "DEADLINE_EXCEEDED",
    "TIMED OUT",
    "CONNECTION RESET",
)


def is_transient_gemini_error(exc: Exception) -> bool:
    upper = str(exc).upper()
    return any(token in upper for token in TRANSIENT_TOKENS)


def dedupe_models(primary: str, fallbacks: list[str]) -> list[str]:
    models: list[str] = []
    for m in [primary, *fallbacks]:
        if m and m not in models:
            models.append(m)
    return models


def generate_structured_with_gemini(
    prompt: str,
    schema: type[T],
    cfg: RuntimeConfig,
    *,
    temperature: float,
    max_attempts: int = 3,
    base_backoff: int = 3,
    item_count: int = 0,
    label: str = "Gemini",
    system_instruction: str | None = None,
    timeout_ms: int = 60_000,
) -> tuple[T | None, str, list[str], str]:
    """Call Gemini API with model fallback and transient retry for a Pydantic schema."""
    warnings: list[str] = []
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        msg = f"缺少 google-genai 依赖: {exc}"
        warnings.append(msg)
        return None, "fallback", warnings, msg

    models = dedupe_models(cfg.gemini_model, list(cfg.llm.get("fallback_models", [])))
    client = genai.Client(
        api_key=cfg.gemini_api_key,
        http_options=types.HttpOptions(timeout=timeout_ms),
    )
    last_error = ""

    for model_name in models:
        for attempt in range(1, max(1, max_attempts) + 1):
            try:
                logger.info(
                    "正在调用 %s (%s)（第 %d/%d 次，输入素材 %d 条）",
                    label,
                    model_name,
                    attempt,
                    max_attempts,
                    item_count,
                )
                config_kwargs: dict[str, object] = {
                    "response_mime_type": "application/json",
                    "response_schema": schema,
                    "temperature": temperature,
                }
                if system_instruction:
                    config_kwargs["system_instruction"] = system_instruction
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(**config_kwargs),
                )
                parsed = getattr(response, "parsed", None)
                if isinstance(parsed, schema):
                    return parsed, model_name, warnings, ""
                text = (response.text or "").strip()
                if text:
                    return schema.model_validate_json(text), model_name, warnings, ""
                last_error = f"{model_name} 返回空响应"
                break
            except Exception as exc:
                safe_exc = cfg.redact_secret(str(exc))
                if len(safe_exc) > 220:
                    safe_exc = safe_exc[:217].rstrip() + "..."
                last_error = f"{model_name} 调用失败: {safe_exc}"
                if is_transient_gemini_error(exc) and attempt < max_attempts:
                    backoff = base_backoff * attempt
                    logger.warning("%s，%d 秒后重试 (%d/%d)...", last_error, backoff, attempt, max_attempts)
                    time.sleep(backoff)
                    continue
                logger.warning(last_error)
                warnings.append(last_error)
                break

    return None, "fallback", warnings, last_error or "Gemini 调用失败"
