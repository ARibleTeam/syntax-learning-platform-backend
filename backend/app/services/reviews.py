from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func as sa_func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import get_or_set_model, user_cache_key
from app.models.saved_code import SavedCode
from app.models.task import Task
from app.models.task_attempt import TaskAttempt
from app.models.timer import TaskTimer
from app.models.topic import Topic
from app.models.user_progress import UserTopicProgress
from app.models.user import User
from app.services.review_selection import CARDS_COUNT, TopicMetrics, choose_review_topics
from app.schemas.review import ReviewItemOut, ReviewsResponse
from app.utils.task_counts import count_tasks_by_topic_ids

class ReviewService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_reviews(self, user: User, limit: int, offset: int) -> ReviewsResponse:
        key = user_cache_key(user.id, "reviews", limit=limit, offset=offset)

        async def _load() -> ReviewsResponse:
            topic_rows = await self.db.execute(
                select(Topic.id, Topic.title, Topic.sort_order)
                .order_by(Topic.sort_order.asc(), Topic.title.asc())
            )
            topics = topic_rows.all()
            topic_ids = [topic_id for topic_id, _, _ in topics]
            if not topic_ids:
                return ReviewsResponse(reviews=[], total=0)

            task_counts = await count_tasks_by_topic_ids(self.db, topic_ids)
            topic_rows_with_tasks = [
                (topic_id, title, sort_order)
                for topic_id, title, sort_order in topics
                if task_counts.get(topic_id, 0) > 0
            ]
            if not topic_rows_with_tasks:
                return ReviewsResponse(reviews=[], total=0)

            solved_rows = await self.db.execute(
                select(Task.topic_id, sa_func.count(sa_func.distinct(TaskAttempt.task_id)))
                .join(TaskAttempt, TaskAttempt.task_id == Task.id)
                .where(
                    TaskAttempt.user_id == user.id,
                    TaskAttempt.success.is_(True),
                )
                .group_by(Task.topic_id)
            )
            solved_map = {topic_id: int(count) for topic_id, count in solved_rows.all()}

            error_rows = await self.db.execute(
                select(Task.topic_id, sa_func.count(TaskAttempt.id))
                .join(Task, TaskAttempt.task_id == Task.id)
                .where(
                    TaskAttempt.user_id == user.id,
                    TaskAttempt.success.is_(False),
                )
                .group_by(Task.topic_id)
            )
            error_map = {topic_id: int(count) for topic_id, count in error_rows.all()}

            progress_rows = await self.db.execute(
                select(
                    UserTopicProgress.topic_id,
                    UserTopicProgress.interval_days,
                    UserTopicProgress.last_reviewed_at,
                )
                .where(UserTopicProgress.user_id == user.id)
            )
            progress_map = {
                topic_id: {
                    "interval_days": interval_days,
                    "last_reviewed_at": last_reviewed_at,
                }
                for topic_id, interval_days, last_reviewed_at in progress_rows.all()
            }

            saved_rows = await self.db.execute(
                select(Task.topic_id, sa_func.max(SavedCode.updated_at))
                .join(Task, SavedCode.task_id == Task.id)
                .where(SavedCode.user_id == user.id)
                .group_by(Task.topic_id)
            )
            saved_last_map = {topic_id: last_at for topic_id, last_at in saved_rows.all()}

            timer_rows = await self.db.execute(
                select(Task.topic_id, sa_func.max(TaskTimer.last_started_at))
                .join(Task, TaskTimer.task_id == Task.id)
                .where(
                    TaskTimer.user_id == user.id,
                    TaskTimer.last_started_at.is_not(None),
                )
                .group_by(Task.topic_id)
            )
            timer_last_map = {topic_id: last_at for topic_id, last_at in timer_rows.all()}

            metrics: list[TopicMetrics] = []
            now = datetime.now(timezone.utc)
            for topic_id, title, sort_order in topic_rows_with_tasks:
                solved = solved_map.get(topic_id, 0)
                progress = progress_map.get(topic_id)
                errors = error_map.get(topic_id, 0)
                attempts = solved + errors
                error_rate = (errors / attempts) if attempts > 0 else 0.0

                saved_dt = saved_last_map.get(topic_id)
                timer_dt = timer_last_map.get(topic_id)
                progress_last = progress["last_reviewed_at"] if progress else None
                last_practice = max(
                    [dt for dt in (saved_dt, timer_dt, progress_last) if dt is not None],
                    default=None,
                )
                days_since_practice: int | None = None
                if last_practice is not None:
                    safe_last = (
                        last_practice if last_practice.tzinfo else last_practice.replace(tzinfo=timezone.utc)
                    )
                    days_since_practice = max(0, (now - safe_last).days)
                due_at = None
                if progress and progress["last_reviewed_at"] is not None:
                    due_at = progress["last_reviewed_at"] + timedelta(days=int(progress["interval_days"]))
                safe_due_at = None
                if due_at is not None:
                    safe_due_at = due_at if due_at.tzinfo else due_at.replace(tzinfo=timezone.utc)

                metrics.append(
                    TopicMetrics(
                        topic_id=topic_id,
                        topic_title=title,
                        sort_order=sort_order,
                        solved_count=solved,
                        error_count=errors,
                        attempts=attempts,
                        error_rate=error_rate,
                        days_since_practice=days_since_practice,
                        due_at=safe_due_at,
                    )
                )

            chosen = choose_review_topics(metrics, now=now, cards_count=CARDS_COUNT)

            total = len(chosen)
            paginated = chosen[offset : offset + limit]

            reviews = [
                ReviewItemOut(
                    id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{user.id}:{m.topic_id}:{reason}")),
                    topicId=str(m.topic_id),
                    topic=m.topic_title,
                    priority=priority,
                    reason=reason,
                    questionCount=task_counts.get(m.topic_id, 0),
                    currentIndex=offset + idx + 1,
                )
                for idx, (m, priority, reason) in enumerate(paginated)
            ]

            return ReviewsResponse(reviews=reviews, total=total)

        cached = await get_or_set_model(key, ReviewsResponse, 45, _load)
        return ReviewsResponse.model_validate(cached)
