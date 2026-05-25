import logging
from dataclasses import dataclass
from datetime import date

from redis.exceptions import RedisError
from sqlalchemy import func as sa_func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import _get_redis_client
from app.config import get_settings
from app.models.daily_task import DailyTaskItem
from app.models.task import Task

logger = logging.getLogger(__name__)
settings = get_settings()


@dataclass
class DailyTaskEnsureResult:
    date: date
    lock_key: str
    status: str


def daily_task_lock_key(day: date) -> str:
    return f"daily-task:lock:{day.isoformat()}"


async def ensure_daily_task_exists(
    db: AsyncSession,
    *,
    day: date | None = None,
) -> DailyTaskEnsureResult:
    target_day = day or date.today()
    lock_key = daily_task_lock_key(target_day)
    lock_acquired = True

    try:
        lock_acquired = bool(
            await _get_redis_client().set(
                lock_key,
                "1",
                ex=settings.DAILY_TASK_LOCK_TTL_SECONDS,
                nx=True,
            )
        )
    except RedisError as exc:
        # Fallback to DB idempotency if Redis lock is temporarily unavailable.
        logger.warning(
            "Daily task generation lock unavailable for date=%s key=%s: %s",
            target_day.isoformat(),
            lock_key,
            exc,
        )

    if not lock_acquired:
        logger.info(
            "Daily task generation skipped: lock denied date=%s key=%s",
            target_day.isoformat(),
            lock_key,
        )
        return DailyTaskEnsureResult(date=target_day, lock_key=lock_key, status="lock_denied")

    existing_count = await db.scalar(
        select(sa_func.count())
        .select_from(DailyTaskItem)
        .where(DailyTaskItem.date == target_day)
    )
    if (existing_count or 0) > 0:
        logger.info("Daily task already exists for date=%s", target_day.isoformat())
        return DailyTaskEnsureResult(date=target_day, lock_key=lock_key, status="already_exists")

    tasks_result = await db.execute(select(Task).order_by(sa_func.random()).limit(3))
    tasks = tasks_result.scalars().all()
    if not tasks:
        logger.info("Daily task generation skipped: no tasks available for date=%s", target_day.isoformat())
        return DailyTaskEnsureResult(date=target_day, lock_key=lock_key, status="no_tasks")

    db.add_all([DailyTaskItem(date=target_day, task_id=task.id) for task in tasks])
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        logger.info("Daily task generation raced but already created for date=%s", target_day.isoformat())
        return DailyTaskEnsureResult(date=target_day, lock_key=lock_key, status="already_exists_race")

    logger.info("Daily task generated for date=%s total=%s", target_day.isoformat(), len(tasks))
    return DailyTaskEnsureResult(date=target_day, lock_key=lock_key, status="generated")
