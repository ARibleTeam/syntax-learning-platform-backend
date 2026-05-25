from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from typing import Any, Literal

from fastapi import HTTPException, status

from app.config import get_settings
from app.utils.prompts import build_analyze_prompt, build_chat_prompt

logger = logging.getLogger(__name__)
settings = get_settings()

AnalyzeStatus = Literal["needs_fix", "improvable", "ideal"]


def _extract_json_candidate(text: str) -> str | None:
    trimmed = text.strip()
    if trimmed.startswith("{") and trimmed.endswith("}"):
        return trimmed

    fenced_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL)
    if fenced_match:
        return fenced_match.group(1).strip()

    brace_match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if brace_match:
        return brace_match.group(0).strip()
    return None


def _normalize_analysis_payload(raw_text: str) -> dict[str, Any]:
    candidate = _extract_json_candidate(raw_text)
    parsed: dict[str, Any] = {}
    if candidate:
        try:
            loaded = json.loads(candidate)
            if isinstance(loaded, dict):
                parsed = loaded
        except json.JSONDecodeError:
            parsed = {}

    explanation = str(parsed.get("explanation") or "").strip()
    if not explanation:
        explanation = raw_text.strip() or "Код выглядит корректно."

    raw_improvements = parsed.get("improvements")
    improvements: list[str] = []
    if isinstance(raw_improvements, list):
        for item in raw_improvements:
            if isinstance(item, str):
                value = item.strip()
                if value:
                    improvements.append(value)
    improvements = improvements[:5]

    raw_fixed_code = parsed.get("fixed_code")
    fixed_code: str | None
    if isinstance(raw_fixed_code, str):
        cleaned = raw_fixed_code.strip()
        fixed_code = cleaned or None
    else:
        fixed_code = None

    raw_status = str(parsed.get("status") or "").strip()
    status: AnalyzeStatus
    if raw_status == "needs_fix":
        status = "needs_fix"
    elif raw_status == "improvable":
        status = "improvable"
    elif raw_status == "ideal":
        status = "ideal"
    elif fixed_code:
        status = "needs_fix"
    elif improvements:
        status = "improvable"
    else:
        status = "ideal"

    if status == "needs_fix" and not fixed_code:
        # Guardrail: if model forgot fixed_code, we degrade to "improvable".
        status = "improvable" if improvements else "ideal"
    if status == "ideal":
        fixed_code = None
        improvements = []
    if status == "improvable" and fixed_code and not improvements:
        improvements = ["Можно улучшить читаемость и упростить выражения."]

    return {
        "status": status,
        "explanation": explanation,
        "fixed_code": fixed_code,
        "improvements": improvements,
    }


def _extract_text(response: Any) -> str:
    choices = getattr(response, "choices", None)
    if isinstance(choices, list) and choices:
        first = choices[0]
        message = getattr(first, "message", None)
        if message is not None:
            content = getattr(message, "content", None)
            if isinstance(content, str):
                return content.strip()

    content = getattr(response, "content", response)
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
                continue
            text = getattr(item, "text", None)
            if isinstance(text, str):
                parts.append(text)
        return "\n".join(parts).strip()
    return str(content).strip()


def _sanitize_plain_text(text: str) -> str:
    # Remove common markdown artifacts that break plain-text rendering in UI.
    cleaned = text.replace("```", "").replace("**", "").replace("__", "")
    cleaned = cleaned.replace("#", "").replace(">", "")
    cleaned = re.sub(r"`([^`]*)`", r"\1", cleaned)
    cleaned = re.sub(r"^[\-\*\u2022]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()


@lru_cache
def _get_client():
    if not settings.GIGACHAT_CREDENTIALS:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "GigaChat credentials are missing. "
                "Set GIGACHAT_CREDENTIALS in backend/.env."
            ),
        )

    try:
        from gigachat import GigaChat
    except Exception as exc:
        logger.exception("gigachat SDK import failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="gigachat SDK is not installed in backend environment.",
        ) from exc

    return GigaChat(
        credentials=settings.GIGACHAT_CREDENTIALS,
        model=settings.GIGACHAT_MODEL,
        timeout=settings.GIGACHAT_TIMEOUT_SECONDS,
        verify_ssl_certs=settings.GIGACHAT_VERIFY_SSL,
    )


def _invoke(prompt: str) -> str:
    client = _get_client()
    try:
        response = client.chat(prompt)
    except Exception as exc:
        logger.exception("GigaChat SDK request failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GigaChat request failed.",
        ) from exc
    text = _extract_text(response)
    normalized = _sanitize_plain_text(text)
    return normalized or "Не удалось получить ответ от GigaChat."


def _invoke_raw(prompt: str) -> str:
    client = _get_client()
    try:
        response = client.chat(prompt)
    except Exception as exc:
        logger.exception("GigaChat SDK request failed")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GigaChat request failed.",
        ) from exc
    text = _extract_text(response).strip()
    return text or "{}"


def generate_code_analysis(
    *,
    task_title: str,
    task_difficulty: str,
    task_description: str,
    user_code: str,
    is_task_solved: bool,
    question: str | None,
) -> dict[str, Any]:
    system_msg, user_msg = build_analyze_prompt(
        task_title=task_title,
        task_difficulty=task_difficulty,
        task_description=task_description,
        user_code=user_code,
        is_task_solved=is_task_solved,
        question=question,
    )
    prompt = (
        f"{system_msg}\n\n"
        "Запрос на анализ:\n"
        f"{user_msg}\n\n"
        "Верни только валидный JSON в одном объекте."
    )
    return _normalize_analysis_payload(_invoke_raw(prompt))


def generate_chat_response(
    *,
    task_title: str,
    task_difficulty: str,
    task_description: str,
    user_message: str,
    user_code: str,
    chat_history: list[dict[str, str]] | None,
) -> str:
    system_msg, messages = build_chat_prompt(
        task_title=task_title,
        task_difficulty=task_difficulty,
        task_description=task_description,
        user_message=user_message,
        user_code=user_code,
        chat_history=chat_history,
    )
    blocks = [f"{system_msg}\n", "Контекст диалога:"]
    for msg in messages:
        role = "assistant" if msg.get("role") == "assistant" else "user"
        blocks.append(f"{role}: {msg.get('content', '')}")
    prompt = "\n\n".join(blocks)
    return _invoke(prompt)
