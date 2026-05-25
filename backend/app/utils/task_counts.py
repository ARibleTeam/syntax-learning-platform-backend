"""Фактическое число задач по темам (COUNT из таблицы tasks)."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.task import Task


async def count_tasks_by_topic_ids(
    db: AsyncSession,
    topic_ids: list[uuid.UUID],
) -> dict[uuid.UUID, int]:
    """Возвращает topic_id -> количество задач. Темы без задач в результат не попадают (считайте как 0)."""
    if not topic_ids:
        return {}
    result = await db.execute(
        select(Task.topic_id, func.count(Task.id))
        .where(Task.topic_id.in_(topic_ids))
        .group_by(Task.topic_id)
    )
    return {tid: int(cnt) for tid, cnt in result.all()}
