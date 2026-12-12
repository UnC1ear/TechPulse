# SPDX-License-Identifier: AGPL-3.0-only
from __future__ import annotations

import json
import time
from typing import TypeVar

import httpx
from pydantic import BaseModel

from src.config import RuntimeConfig
from src.gemini_client import generate_structured_with_gemini

T = TypeVar("T", bound=BaseModel)


def generate_structured(
    prompt: str, schema: type[T], cfg: RuntimeConfig, *, temperature: float,
    max_attempts: int = 3, base_backoff: int = 3, item_count: int = 0,
    label: str = "摘要", system_instruction: str | None = None,
) -> tuple[T | None, str, list[str], str]:
    if cfg.llm_provider == "gemini":
        return generate_structured_with_gemini(
            prompt, schema, cfg, temperature=temperature, max_attempts=max_attempts,
            base_backoff=base_backoff, item_count=item_count, label=label,
            system_instruction=system_instruction,
        )
    if cfg.llm_provider != "openai":
        raise ValueError(f"Unsupported LLM provider: {cfg.llm_provider}")
    if not cfg.llm_ready:
        error = "OpenAI 兼容接口需要 OPENAI_BASE_URL 和 OPENAI_MODEL"
        return None, "fallback", [error], error

    schema_prompt = "Return only a JSON object matching this JSON schema: " + json.dumps(
        schema.model_json_schema(), ensure_ascii=False
    )
    system_content = f"{system_instruction.strip()}\n\n{schema_prompt}" if system_instruction else schema_prompt

    # Use prompt-based JSON for providers without response_format support.
    # All output is still validated against the same schema used for Gemini.
    payload = {
        "model": cfg.openai_model,
        "messages": [
            {"role": "system", "content": system_content},
            {"role": "user", "content": prompt},
        ],
        "temperature": temperature,
    }
    headers = {"Authorization": f"Bearer {cfg.openai_api_key}"} if cfg.openai_api_key else {}
    error = "模型调用失败"
    with httpx.Client(timeout=90, follow_redirects=False) as client:
        for attempt in range(max(1, max_attempts)):
            try:
                response = client.post(cfg.openai_base_url.rstrip("/") + "/chat/completions",
                                       json=payload, headers=headers)
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"].strip()
                if content.startswith("```") and content.endswith("```"):
                    content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
                return schema.model_validate_json(content), cfg.openai_model, [], ""
            except Exception as exc:
                # Never include the response body (or credentials) in archived errors.
                error = f"OpenAI 兼容接口调用失败 ({type(exc).__name__})"
                transient = isinstance(exc, httpx.TransportError) or (
                    isinstance(exc, httpx.HTTPStatusError)
                    and (exc.response.status_code == 429 or exc.response.status_code >= 500)
                )
                if not transient or attempt + 1 >= max_attempts:
                    break
                time.sleep(base_backoff * (attempt + 1))
    return None, "fallback", [error], error
