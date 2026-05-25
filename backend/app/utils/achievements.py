"""
Система автоматической разблокировки достижений.

Вызывается после ключевых действий (решение задачи, обновление стрика).
Проверяет все невыполненные достижения по condition_key / condition_value
и разблокирует их, создавая уведомления.
"""

from datetime import date, timedelta

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.achievement import Achievement, UserAchievement
from app.models.notification import Notification
from app.models.task import Task
from app.models.task_attempt import TaskAttempt
from app.models.topic import Topic
from app.models.user import User


async def check_achievements(user: User, db: AsyncSession) -> list[str]:
    """Check all conditions and unlock achievements. Returns newly unlocked titles."""
    result = await db.execute(select(Achievement).where(Achievement.condition_key.isnot(None)))
    achievements = result.scalars().all()

    ua_result = await db.execute(
        select(UserAchievement.achievement_id).where(UserAchievement.user_id == user.id)
    )
    unlocked_ids = {row[0] for row in ua_result.all()}

    newly_unlocked: list[str] = []

    for ach in achievements:
        if ach.id in unlocked_ids:
            continue

        met = await _check_condition(ach.condition_key, ach.condition_value, user, db)
        if not met:
            continue

        existing = await db.execute(
            select(UserAchievement).where(
                UserAchievement.user_id == user.id,
                UserAchievement.achievement_id == ach.id,
            )
        )
        ua = existing.scalar_one_or_none()
        if ua is None:
            ua = UserAchievement(user_id=user.id, achievement_id=ach.id)
            db.add(ua)

        db.add(Notification(
            user_id=user.id,
            title="Новое достижение!",
            message=f"Вы получили достижение «{ach.title}» — {ach.description}",
            type="achievement",
        ))
        newly_unlocked.append(ach.title)

    if newly_unlocked:
        await db.flush()

    return newly_unlocked


async def _check_condition(key: str, value: int, user: User, db: AsyncSession) -> bool:
    checkers = {
        "streak_days": _check_streak,
        "total_solved": _check_total_solved,
        "total_errors": _check_total_errors,
        "topic_accuracy_pct": _check_topic_accuracy,
        "first_completed_topic": _check_first_completed_topic,
        "hard_topics_all": _check_hard_topics,
    }
    checker = checkers.get(key)
    if checker is None:
        return False
    return await checker(user, db, value)


async def _check_streak(user: User, db: AsyncSession, min_days: int) -> bool:
    result = await db.execute(
        select(func.date(TaskAttempt.created_at))
        .where(
            TaskAttempt.user_id == user.id,
        )
        .group_by(func.date(TaskAttempt.created_at))
        .order_by(func.date(TaskAttempt.created_at).desc())
    )
    active_dates = {row[0] for row in result.all()}
    if not active_dates:
        return False

    streak = 0
    current = date.today()
    if current not in active_dates:
        current -= timedelta(days=1)
    if current not in active_dates:
        return False

    while current in active_dates:
        streak += 1
        current -= timedelta(days=1)

    return streak >= min_days


async def _check_total_solved(user: User, db: AsyncSession, min_count: int) -> bool:
    result = await db.execute(
        select(func.count(func.distinct(TaskAttempt.task_id)))
        .where(TaskAttempt.user_id == user.id, TaskAttempt.success.is_(True))
    )
    return (result.scalar() or 0) >= min_count


async def _check_total_errors(user: User, db: AsyncSession, min_count: int) -> bool:
    result = await db.execute(
        select(func.count())
        .select_from(TaskAttempt)
        .where(TaskAttempt.user_id == user.id, TaskAttempt.success.is_(False))
    )
    return (result.scalar() or 0) >= min_count


async def _check_topic_accuracy(_user: User, db: AsyncSession, _value: int) -> bool:
    """100% accuracy: completed topic with 0 errors."""
    failed_topics_sq = (
        select(Task.topic_id)
        .join(TaskAttempt, TaskAttempt.task_id == Task.id)
        .where(TaskAttempt.user_id == _user.id, TaskAttempt.success.is_(False))
        .group_by(Task.topic_id)
        .subquery()
    )
    result = await db.execute(
        select(Task.topic_id)
        .outerjoin(
            TaskAttempt,
            (TaskAttempt.task_id == Task.id)
            & (TaskAttempt.user_id == _user.id)
            & (TaskAttempt.success.is_(True)),
        )
        .where(~Task.topic_id.in_(select(failed_topics_sq.c.topic_id)))
        .group_by(Task.topic_id)
        .having(func.count(Task.id) > 0)
        .having(func.count(func.distinct(TaskAttempt.task_id)) == func.count(Task.id))
    )
    return result.first() is not None


async def _check_first_completed_topic(user: User, db: AsyncSession, min_count: int) -> bool:
    """At least N topics where all topic tasks are actually solved by user."""
    fully_completed_topics_sq = (
        select(Task.topic_id.label("topic_id"))
        .outerjoin(
            TaskAttempt,
            (TaskAttempt.task_id == Task.id)
            & (TaskAttempt.user_id == user.id)
            & (TaskAttempt.success.is_(True)),
        )
        .group_by(Task.topic_id)
        .having(func.count(Task.id) > 0)
        .having(func.count(func.distinct(TaskAttempt.task_id)) == func.count(Task.id))
        .subquery()
    )
    result = await db.execute(select(func.count()).select_from(fully_completed_topics_sq))
    needed = max(1, min_count)
    return (result.scalar() or 0) >= needed


async def _check_hard_topics(user: User, db: AsyncSession, _value: int) -> bool:
    hard_q = await db.execute(select(Topic.id).where(Topic.difficulty == "Hard"))
    hard_ids = {row[0] for row in hard_q.all()}
    if not hard_ids:
        return False

    completed_hard_sq = (
        select(Task.topic_id.label("topic_id"))
        .where(Task.topic_id.in_(hard_ids))
        .outerjoin(
            TaskAttempt,
            (TaskAttempt.task_id == Task.id)
            & (TaskAttempt.user_id == user.id)
            & (TaskAttempt.success.is_(True)),
        )
        .group_by(Task.topic_id)
        .having(func.count(Task.id) > 0)
        .having(func.count(func.distinct(TaskAttempt.task_id)) == func.count(Task.id))
    )
    completed_q = await db.execute(completed_hard_sq)
    return {row[0] for row in completed_q.all()} == hard_ids
