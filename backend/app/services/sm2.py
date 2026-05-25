from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.user_progress import UserTopicProgress

MIN_EASE_FACTOR = 1.3
INITIAL_EASE_FACTOR = 2.5


@dataclass(slots=True)
class Sm2State:
    repetition: int
    interval_days: int
    ease_factor: float
    last_reviewed_at: datetime


def _normalize_now(now: datetime | None) -> datetime:
    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        return current.replace(tzinfo=timezone.utc)
    return current


def compute_sm2_state(
    *,
    quality: int,
    repetition: int,
    interval_days: int,
    ease_factor: float,
    now: datetime | None = None,
) -> Sm2State:
    q = max(0, min(5, int(quality)))
    ef = max(MIN_EASE_FACTOR, float(ease_factor or INITIAL_EASE_FACTOR))
    rep = max(0, int(repetition or 0))
    interval = max(0, int(interval_days or 0))
    reviewed_at = _normalize_now(now)

    if q < 3:
        rep = 0
        interval = 1
    else:
        rep += 1
        if rep == 1:
            interval = 1
        elif rep == 2:
            interval = 6
        else:
            interval = max(1, round(interval * ef))

    ef = max(MIN_EASE_FACTOR, ef + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)))
    return Sm2State(
        repetition=rep,
        interval_days=interval,
        ease_factor=ef,
        last_reviewed_at=reviewed_at,
    )


def apply_sm2_to_topic_progress(
    progress: "UserTopicProgress",
    *,
    quality: int,
    now: datetime | None = None,
) -> None:
    state = compute_sm2_state(
        quality=quality,
        repetition=progress.repetition,
        interval_days=progress.interval_days,
        ease_factor=progress.ease_factor,
        now=now,
    )
    progress.repetition = state.repetition
    progress.interval_days = state.interval_days
    progress.ease_factor = state.ease_factor
    progress.last_reviewed_at = state.last_reviewed_at
