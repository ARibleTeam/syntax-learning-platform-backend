import sys
import unittest
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.sm2 import MIN_EASE_FACTOR, compute_sm2_state


class Sm2StateTests(unittest.TestCase):
    def test_intervals_grow_on_success(self) -> None:
        now = datetime(2026, 4, 9, tzinfo=timezone.utc)
        first = compute_sm2_state(
            quality=4,
            repetition=0,
            interval_days=0,
            ease_factor=2.5,
            now=now,
        )
        second = compute_sm2_state(
            quality=4,
            repetition=first.repetition,
            interval_days=first.interval_days,
            ease_factor=first.ease_factor,
            now=now,
        )
        third = compute_sm2_state(
            quality=4,
            repetition=second.repetition,
            interval_days=second.interval_days,
            ease_factor=second.ease_factor,
            now=now,
        )
        self.assertEqual(first.interval_days, 1)
        self.assertEqual(second.interval_days, 6)
        self.assertGreaterEqual(third.interval_days, 6)

    def test_resets_on_low_quality(self) -> None:
        now = datetime(2026, 4, 9, tzinfo=timezone.utc)
        state = compute_sm2_state(
            quality=2,
            repetition=5,
            interval_days=30,
            ease_factor=2.4,
            now=now,
        )
        self.assertEqual(state.repetition, 0)
        self.assertEqual(state.interval_days, 1)

    def test_ease_factor_lower_bound(self) -> None:
        now = datetime(2026, 4, 9, tzinfo=timezone.utc)
        state = compute_sm2_state(
            quality=0,
            repetition=2,
            interval_days=6,
            ease_factor=1.3,
            now=now,
        )
        self.assertGreaterEqual(state.ease_factor, MIN_EASE_FACTOR)


if __name__ == "__main__":
    unittest.main()
