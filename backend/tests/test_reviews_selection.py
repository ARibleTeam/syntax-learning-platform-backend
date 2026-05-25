import sys
import unittest
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.review_selection import (
    REASON_NEEDS_PRACTICE,
    REASON_PRACTICE,
    TopicMetrics,
    choose_review_topics,
    learning_reason,
)


def _metric(
    title: str,
    *,
    sort_order: int,
    solved_count: int = 0,
    error_count: int = 0,
    attempts: int = 0,
    error_rate: float = 0.0,
    days_since_practice: int | None = None,
    due_at: datetime | None = None,
) -> TopicMetrics:
    return TopicMetrics(
        topic_id=uuid.uuid4(),
        topic_title=title,
        sort_order=sort_order,
        solved_count=solved_count,
        error_count=error_count,
        attempts=attempts,
        error_rate=error_rate,
        days_since_practice=days_since_practice,
        due_at=due_at,
    )


class LearningReasonTests(unittest.TestCase):
    def test_strong_errors_label(self) -> None:
        m = _metric("X", sort_order=1, attempts=5, error_rate=0.5, solved_count=5, error_count=5)
        self.assertEqual(learning_reason(m), REASON_NEEDS_PRACTICE)

    def test_neutral_label_for_moderate_progress(self) -> None:
        m = _metric("X", sort_order=1, attempts=3, error_rate=0.2, solved_count=3, error_count=0)
        self.assertEqual(learning_reason(m), REASON_PRACTICE)


class ReviewSelectionTests(unittest.TestCase):
    def test_returns_three_items_when_available(self) -> None:
        now = datetime(2026, 4, 9, tzinfo=timezone.utc)
        metrics = [
            _metric("A", sort_order=1, attempts=3, error_rate=0.6, due_at=now - timedelta(days=2)),
            _metric("B", sort_order=2, attempts=4, error_rate=0.3, due_at=now - timedelta(days=1)),
            _metric("C", sort_order=3, attempts=0, error_rate=0.0, due_at=None),
            _metric("D", sort_order=4, attempts=0, error_rate=0.0, due_at=None),
        ]
        chosen = choose_review_topics(metrics, now=now, cards_count=3)
        self.assertEqual(len(chosen), 3)
        self.assertEqual(chosen[0][1], "high")

    def test_picks_most_overdue_first(self) -> None:
        now = datetime(2026, 4, 9, tzinfo=timezone.utc)
        oldest = _metric("Oldest", sort_order=1, attempts=1, due_at=now - timedelta(days=5))
        newer = _metric("Newer", sort_order=2, attempts=1, due_at=now - timedelta(days=1))
        another = _metric("Another", sort_order=3, attempts=0, due_at=None)
        chosen = choose_review_topics([newer, oldest, another], now=now, cards_count=3)
        self.assertEqual(chosen[0][0].topic_title, "Oldest")

    def test_fallback_for_new_user(self) -> None:
        now = datetime(2026, 4, 9, tzinfo=timezone.utc)
        metrics = [
            _metric("T1", sort_order=1),
            _metric("T2", sort_order=2),
            _metric("T3", sort_order=3),
        ]
        chosen = choose_review_topics(metrics, now=now, cards_count=3)
        self.assertEqual(len(chosen), 3)
        self.assertEqual(chosen[0][1], "high")


if __name__ == "__main__":
    unittest.main()
