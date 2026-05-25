import uuid

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.topic import Topic
from app.models.user import User
from app.models.user_progress import UserTopicProgress
from app.models.task import Task
from app.models.task_attempt import TaskAttempt
from app.schemas.topic import TopicResponse, TopicListResponse, TheorySectionResponse
from app.utils.task_counts import count_tasks_by_topic_ids
from fastapi import HTTPException, status


class TopicService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _get_progress_map(self, user_id: uuid.UUID) -> dict[uuid.UUID, UserTopicProgress]:
        result = await self.db.execute(
            select(UserTopicProgress).where(UserTopicProgress.user_id == user_id)
        )
        return {p.topic_id: p for p in result.scalars().all()}

    async def _get_solved_counts(self, user_id: uuid.UUID) -> dict[uuid.UUID, int]:
        result = await self.db.execute(
            select(Task.topic_id, func.count(func.distinct(TaskAttempt.task_id)))
            .join(TaskAttempt, TaskAttempt.task_id == Task.id)
            .where(TaskAttempt.user_id == user_id, TaskAttempt.success.is_(True))
            .group_by(Task.topic_id)
        )
        return dict(result.all())

    async def _get_error_counts(self, user_id: uuid.UUID) -> dict[uuid.UUID, int]:
        result = await self.db.execute(
            select(Task.topic_id, func.count())
            .join(TaskAttempt, TaskAttempt.task_id == Task.id)
            .where(TaskAttempt.user_id == user_id, TaskAttempt.success.is_(False))
            .group_by(Task.topic_id)
        )
        return dict(result.all())

    def _topic_to_response(
        self,
        topic: Topic,
        progress: UserTopicProgress | None,
        solved: int,
        task_total: int,
        *,
        include_theory: bool = True,
        error_count: int = 0,
    ) -> TopicResponse:
        long_descr = getattr(topic, "long_description", None)
        theory_sections = (
            [
                TheorySectionResponse(title=s.title, content=s.content)
                for s in topic.theory_sections
            ]
            if include_theory and topic.theory_sections
            else None
        )

        status = "completed" if task_total > 0 and solved >= task_total else "active"
        return TopicResponse(
            id=str(topic.id),
            title=topic.title,
            subtitle=topic.subtitle,
            progress=solved,
            total=task_total,
            status=status,
            color=topic.color,
            difficulty=topic.difficulty,
            codeSnippet=topic.code_snippet,
            longDescription=long_descr,
            theorySections=theory_sections,
            solvedCount=solved,
            errorCount=error_count,
        )

    async def list_topics_for_user(self, user: User, limit: int, offset: int) -> TopicListResponse:
        total_q = await self.db.execute(select(func.count()).select_from(Topic))
        total = total_q.scalar() or 0

        result = await self.db.execute(
            select(Topic)
            # теорию не подгружаем в общем списке, чтобы уменьшить объем данных;
            # она будет запрошена отдельно при открытии страницы теории
            .order_by(Topic.sort_order)
            .offset(offset)
            .limit(limit)
        )
        topics = result.scalars().all()
        progress_map = await self._get_progress_map(user.id)
        solved_map = await self._get_solved_counts(user.id)
        error_map = await self._get_error_counts(user.id)
        task_totals = await count_tasks_by_topic_ids(self.db, [t.id for t in topics])

        return TopicListResponse(
            topics=[
                self._topic_to_response(
                    t,
                    progress_map.get(t.id),
                    solved_map.get(t.id, 0),
                    task_totals.get(t.id, 0),
                    error_count=error_map.get(t.id, 0),
                    include_theory=False,
                )
                for t in topics
            ],
            total=total,
        )

    async def get_topic_for_user(self, user: User, topic_id: str) -> TopicResponse:
        tid = uuid.UUID(topic_id)
        result = await self.db.execute(
            select(Topic)
            .options(
                selectinload(Topic.theory_sections),
            )
            .where(Topic.id == tid)
        )
        topic = result.scalar_one_or_none()
        if topic is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")

        progress_map = await self._get_progress_map(user.id)
        solved_map = await self._get_solved_counts(user.id)
        error_map = await self._get_error_counts(user.id)
        task_totals = await count_tasks_by_topic_ids(self.db, [topic.id])
        return self._topic_to_response(
            topic,
            progress_map.get(topic.id),
            solved_map.get(topic.id, 0),
            task_totals.get(topic.id, 0),
            error_count=error_map.get(topic.id, 0),
        )

