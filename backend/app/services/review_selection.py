from __future__ import annotations

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

REASON_START_LEARNING = "Начните изучать"
REASON_DUE = "Просрочено"
REASON_NEXT_REVIEW = "Следующая к повторению"
# Темы без устойчивого SM-2 (есть попытки, но без due_at).
REASON_PRACTICE = "Полезно повторить"
# Заметная доля ошибок при достаточном числе попыток.
REASON_NEEDS_PRACTICE = "Нужна практика"

MIN_ATTEMPTS_STRONG_ERROR_LABEL = 5
ERROR_RATE_STRONG = 0.45

CARDS_COUNT = 3


@dataclass(slots=True)
class TopicMetrics:
    topic_id: uuid.UUID
    topic_title: str
    sort_order: int
    solved_count: int
    error_count: int
    attempts: int
    error_rate: float
    days_since_practice: int | None
    due_at: datetime | None


def learning_reason(m: TopicMetrics) -> str:
    if m.attempts >= MIN_ATTEMPTS_STRONG_ERROR_LABEL and m.error_rate >= ERROR_RATE_STRONG:
        return REASON_NEEDS_PRACTICE
    return REASON_PRACTICE


def choose_review_topics(
    metrics: list[TopicMetrics],
    *,
    now: datetime,
    cards_count: int = CARDS_COUNT,
) -> list[tuple[TopicMetrics, str, str]]:
    chosen: list[tuple[TopicMetrics, str, str]] = []
    used_topics: set[uuid.UUID] = set()

    due_candidates = [m for m in metrics if m.due_at is not None and m.due_at <= now]
    due_candidates.sort(key=lambda m: (m.due_at, -m.error_rate, -m.attempts, m.topic_title))

    learning_candidates = [m for m in metrics if m.due_at is None and m.attempts > 0]
    learning_candidates.sort(
        key=lambda m: (-m.error_rate, -(m.days_since_practice or 0), -m.attempts, m.topic_title)
    )

    new_candidates = [m for m in metrics if m.attempts == 0]
    new_candidates.sort(key=lambda m: (m.sort_order, m.topic_title))

    upcoming_candidates = [m for m in metrics if m.due_at is not None and m.due_at > now]
    upcoming_candidates.sort(key=lambda m: (m.due_at, m.topic_title))

    def push_candidates(
        candidates: list[TopicMetrics],
        reason: str | Callable[[TopicMetrics], str],
        high_first: bool = False,
    ) -> None:
        nonlocal chosen
        for candidate in candidates:
            if len(chosen) >= cards_count:
                return
            if candidate.topic_id in used_topics:
                continue
            priority = "high" if high_first and len(chosen) == 0 else "low"
            label = reason(candidate) if callable(reason) else reason
            chosen.append((candidate, priority, label))
            used_topics.add(candidate.topic_id)

    push_candidates(due_candidates, REASON_DUE, high_first=True)
    push_candidates(learning_candidates, learning_reason, high_first=True)
    push_candidates(upcoming_candidates, REASON_NEXT_REVIEW, high_first=True)
    push_candidates(new_candidates, REASON_START_LEARNING, high_first=True)

    if len(chosen) < cards_count:
        fallback_topics = [m for m in metrics if m.topic_id not in used_topics]
        fallback_topics.sort(key=lambda m: (m.sort_order, m.topic_title))
        push_candidates(fallback_topics, REASON_NEXT_REVIEW, high_first=True)

    if chosen and chosen[0][1] != "high":
        first_m, _, first_reason = chosen[0]
        chosen[0] = (first_m, "high", first_reason)
    return chosen
