import sys
import unittest
from datetime import date, datetime, timezone
from pathlib import Path
import types

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Provide lightweight redis stubs for environments without redis package.
if "redis" not in sys.modules:
    redis_module = types.ModuleType("redis")
    redis_asyncio_module = types.ModuleType("redis.asyncio")
    redis_exceptions_module = types.ModuleType("redis.exceptions")

    class _RedisStub:
        @staticmethod
        def from_url(*args, **kwargs):
            return _RedisStub()

    class _RedisErrorStub(Exception):
        pass

    redis_asyncio_module.Redis = _RedisStub
    redis_exceptions_module.RedisError = _RedisErrorStub
    sys.modules["redis"] = redis_module
    sys.modules["redis.asyncio"] = redis_asyncio_module
    sys.modules["redis.exceptions"] = redis_exceptions_module

from app.cache import daily_tasks_cache_key, seconds_until_next_local_midnight


class DailyTaskCacheHelpersTests(unittest.TestCase):
    def test_daily_tasks_cache_key_uses_date(self) -> None:
        self.assertEqual(
            daily_tasks_cache_key(date(2026, 4, 9)),
            "cache:v1:daily_tasks:2026-04-09",
        )

    def test_seconds_until_next_local_midnight_is_positive(self) -> None:
        now = datetime(2026, 4, 9, 12, 30, 0, tzinfo=timezone.utc)
        self.assertEqual(seconds_until_next_local_midnight(now), 41400)


if __name__ == "__main__":
    unittest.main()
