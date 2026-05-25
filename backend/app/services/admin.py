import uuid
from datetime import datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy import case, delete, exists, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.achievement import Achievement, UserAchievement
from app.models.notification import Notification
from app.models.solution import TaskSolution
from app.models.task import Task, TaskExample
from app.models.task_attempt import TaskAttempt
from app.models.topic import TheorySection, Topic
from app.models.user import User
from app.models.user_progress import UserTopicProgress
from app.models.user_xp_event import UserXpEvent
from app.schemas.admin import (
    AdminTaskExportItem,
    AdminTaskExportResponse,
    AdminTaskImportRequest,
    AdminTaskCreateWithRelationsRequest,
    AdminTheoryExportResponse,
    AdminTheoryImportRequest,
    AdminTheorySectionExportItem,
    AdminTheoryTopicExportItem,
    AdminTheoryTopicCreateRequest,
    AdminTheoryTopicDetailResponse,
    AdminTheoryTopicItem,
    AdminTheoryTopicListResponse,
    AdminTheoryTopicUpdateRequest,
    AdminUserAchievementItem,
    AdminUserExportItem,
    AdminUserExportResponse,
    AdminUserImportRequest,
    AdminUserCreateRequest,
    AdminUserUpdateRequest,
    AdminUserDailyActivityItem,
    AdminUserDetail,
    AdminUserDetailResponse,
    AdminUserListItem,
    AdminUserListResponse,
    AdminUserNotificationItem,
    AdminUserTopicProgressItem,
    AdminTaskDetail,
    AdminTaskDetailResponse,
    AdminTaskExampleItem,
    AdminTaskExamplesUpdateRequest,
    AdminTaskListItem,
    AdminTaskListResponse,
    AdminTaskSolutionItem,
    AdminTaskSolutionUpdateRequest,
    AdminTaskUpdateRequest,
    AdminTheorySectionCreateRequest,
    AdminTheorySectionDetailResponse,
    AdminTheorySectionItem,
    AdminTheorySectionListResponse,
    AdminTheorySectionUpdateRequest,
)
from app.utils.security import hash_password
from app.utils.progression import level_state_from_total_xp, total_xp_from_level_state


class AdminService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def list_tasks(
        self,
        *,
        limit: int,
        offset: int,
        topic_id: str | None,
        query: str | None,
        sort_by: str,
        sort_dir: str,
    ) -> AdminTaskListResponse:
        filters = []
        if topic_id:
            filters.append(Task.topic_id == uuid.UUID(topic_id))
        if query:
            like_value = f"%{query.strip()}%"
            if like_value != "%%":
                filters.append(
                    or_(
                        Task.title.ilike(like_value),
                        Task.description.ilike(like_value),
                    )
                )

        total_stmt = select(func.count()).select_from(Task)
        if filters:
            total_stmt = total_stmt.where(*filters)
        total = (await self.db.execute(total_stmt)).scalar_one()

        difficulty_order = case(
            (Task.difficulty == "Easy", 1),
            (Task.difficulty == "Medium", 2),
            (Task.difficulty == "Hard", 3),
            else_=4,
        )
        sort_column = Task.title if sort_by == "title" else difficulty_order
        order_clause = sort_column.asc() if sort_dir == "asc" else sort_column.desc()

        stmt = (
            select(Task)
            .options(selectinload(Task.topic))
            .order_by(order_clause, Task.title.asc())
            .offset(offset)
            .limit(limit)
        )
        if filters:
            stmt = stmt.where(*filters)
        tasks = (await self.db.execute(stmt)).scalars().all()

        return AdminTaskListResponse(
            tasks=[
                AdminTaskListItem(
                    id=str(task.id),
                    title=task.title,
                    difficulty=task.difficulty,
                    topicId=str(task.topic_id),
                    topicTitle=task.topic.title if task.topic else "",
                )
                for task in tasks
            ],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def get_task_detail(self, task_id: str) -> AdminTaskDetailResponse:
        task = await self._get_task_or_404(task_id)
        return AdminTaskDetailResponse(task=self._map_task_detail(task))

    async def export_tasks(self) -> AdminTaskExportResponse:
        stmt = (
            select(Task)
            .options(
                selectinload(Task.topic),
                selectinload(Task.examples),
                selectinload(Task.solution),
            )
            .order_by(Task.title.asc())
        )
        tasks = (await self.db.execute(stmt)).scalars().all()
        result: list[AdminTaskExportItem] = []
        for task in tasks:
            if task.solution is None:
                continue
            result.append(
                AdminTaskExportItem(
                    title=task.title,
                    description=task.description,
                    difficulty=task.difficulty,
                    starterCode=task.starter_code,
                    topicId=str(task.topic_id),
                    topicTitle=task.topic.title if task.topic else None,
                    examples=[
                        {
                            "id": str(example.id),
                            "input": example.input,
                            "output": example.output,
                            "hidden": example.hidden,
                            "sortOrder": example.sort_order,
                        }
                        for example in sorted(task.examples, key=lambda item: item.sort_order)
                    ],
                    solution={
                        "id": str(task.solution.id),
                        "code": task.solution.code,
                        "author": task.solution.author,
                        "description": task.solution.description,
                    },
                )
            )
        return AdminTaskExportResponse(tasks=result)

    async def import_tasks(self, payload: AdminTaskImportRequest) -> dict:
        imported = 0
        for item in payload.tasks:
            topic = None
            if item.topicId:
                topic = await self.db.get(Topic, uuid.UUID(item.topicId))
            if topic is None and item.topicTitle:
                topic = (
                    await self.db.execute(select(Topic).where(Topic.title == item.topicTitle).limit(1))
                ).scalar_one_or_none()
            if topic is None:
                continue

            existing = (
                await self.db.execute(
                    select(Task)
                    .options(selectinload(Task.examples), selectinload(Task.solution))
                    .where(Task.title == item.title, Task.topic_id == topic.id)
                    .limit(1)
                )
            ).scalar_one_or_none()
            if existing is None:
                existing = Task(topic_id=topic.id, title=item.title)
                self.db.add(existing)
                await self.db.flush()

            existing.description = item.description
            existing.difficulty = item.difficulty
            existing.starter_code = item.starterCode

            for example in list(existing.examples):
                await self.db.delete(example)
            await self.db.flush()
            for index, example in enumerate(item.examples):
                self.db.add(
                    TaskExample(
                        task_id=existing.id,
                        input=example.input,
                        output=example.output,
                        hidden=example.hidden,
                        sort_order=example.sortOrder if example.sortOrder is not None else index,
                    )
                )

            if existing.solution is None:
                existing.solution = TaskSolution(task_id=existing.id)
                self.db.add(existing.solution)
            existing.solution.code = item.solution.code
            existing.solution.author = item.solution.author
            existing.solution.description = item.solution.description

            imported += 1

        await self.db.commit()
        return {"ok": True, "imported": imported}

    async def list_theory_sections(
        self,
        *,
        limit: int,
        offset: int,
        topic_id: str,
    ) -> AdminTheorySectionListResponse:
        topic_uuid = uuid.UUID(topic_id)
        filters = [TheorySection.topic_id == topic_uuid]

        total_stmt = select(func.count()).select_from(TheorySection).where(*filters)
        total = (await self.db.execute(total_stmt)).scalar_one()

        stmt = (
            select(TheorySection)
            .where(*filters)
            .order_by(TheorySection.sort_order.asc(), TheorySection.title.asc())
            .offset(offset)
            .limit(limit)
        )
        sections = (await self.db.execute(stmt)).scalars().all()

        return AdminTheorySectionListResponse(
            sections=[self._map_theory_section_item(section) for section in sections],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def list_theory_topics(
        self,
        *,
        limit: int,
        offset: int,
        query: str | None,
    ) -> AdminTheoryTopicListResponse:
        filters = []
        if query:
            like_value = f"%{query.strip()}%"
            if like_value != "%%":
                section_match = exists(
                    select(1).where(
                        TheorySection.topic_id == Topic.id,
                        or_(
                            TheorySection.title.ilike(like_value),
                            TheorySection.content.ilike(like_value),
                        ),
                    )
                )
                filters.append(
                    or_(
                        Topic.title.ilike(like_value),
                        Topic.subtitle.ilike(like_value),
                        Topic.long_description.ilike(like_value),
                        Topic.code_snippet.ilike(like_value),
                        section_match,
                    )
                )

        total_stmt = select(func.count()).select_from(Topic)
        if filters:
            total_stmt = total_stmt.where(*filters)
        total = (await self.db.execute(total_stmt)).scalar_one()

        stmt = select(Topic).order_by(Topic.sort_order.asc(), Topic.title.asc()).offset(offset).limit(limit)
        if filters:
            stmt = stmt.where(*filters)
        topic_rows = (await self.db.execute(stmt)).scalars().all()

        return AdminTheoryTopicListResponse(
            topics=[
                AdminTheoryTopicItem(
                    id=str(topic.id),
                    title=topic.title,
                    subtitle=topic.subtitle,
                    difficulty=topic.difficulty,
                    color=topic.color,
                    longDescription=topic.long_description,
                    codeSnippet=topic.code_snippet,
                )
                for topic in topic_rows
            ],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def export_theory(self) -> AdminTheoryExportResponse:
        stmt = (
            select(Topic)
            .options(selectinload(Topic.theory_sections))
            .order_by(Topic.sort_order.asc(), Topic.title.asc())
        )
        topics = (await self.db.execute(stmt)).scalars().all()
        return AdminTheoryExportResponse(
            topics=[
                AdminTheoryTopicExportItem(
                    title=topic.title,
                    subtitle=topic.subtitle,
                    difficulty=topic.difficulty,
                    color=topic.color,
                    longDescription=topic.long_description,
                    codeSnippet=topic.code_snippet,
                    sortOrder=topic.sort_order,
                    sections=[
                        AdminTheorySectionExportItem(
                            title=section.title,
                            content=section.content,
                            sortOrder=section.sort_order,
                        )
                        for section in sorted(topic.theory_sections, key=lambda item: item.sort_order)
                    ],
                )
                for topic in topics
            ]
        )

    async def import_theory(self, payload: AdminTheoryImportRequest) -> dict:
        imported = 0
        for item in payload.topics:
            topic = (
                await self.db.execute(select(Topic).where(Topic.title == item.title).limit(1))
            ).scalar_one_or_none()
            if topic is None:
                topic = Topic(
                    title=item.title,
                    subtitle=item.subtitle,
                    difficulty=item.difficulty,
                    color=item.color,
                    long_description=item.longDescription,
                    code_snippet=item.codeSnippet,
                    sort_order=item.sortOrder,
                )
                self.db.add(topic)
                await self.db.flush()
            else:
                topic.subtitle = item.subtitle
                topic.difficulty = item.difficulty
                topic.color = item.color
                topic.long_description = item.longDescription
                topic.code_snippet = item.codeSnippet
                topic.sort_order = item.sortOrder

            existing_sections = (
                await self.db.execute(select(TheorySection).where(TheorySection.topic_id == topic.id))
            ).scalars().all()
            for section in existing_sections:
                await self.db.delete(section)
            await self.db.flush()
            for index, section in enumerate(item.sections):
                self.db.add(
                    TheorySection(
                        topic_id=topic.id,
                        title=section.title,
                        content=section.content,
                        sort_order=section.sortOrder if section.sortOrder is not None else index,
                    )
                )
            imported += 1

        await self.db.commit()
        return {"ok": True, "imported": imported}

    async def get_theory_topic_detail(self, topic_id: str) -> AdminTheoryTopicDetailResponse:
        topic = await self.db.get(Topic, uuid.UUID(topic_id))
        if topic is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
        return AdminTheoryTopicDetailResponse(
            topic=AdminTheoryTopicItem(
                id=str(topic.id),
                title=topic.title,
                subtitle=topic.subtitle,
                difficulty=topic.difficulty,
                color=topic.color,
                longDescription=topic.long_description,
                codeSnippet=topic.code_snippet,
            )
        )

    async def create_theory_topic(
        self,
        payload: AdminTheoryTopicCreateRequest,
    ) -> AdminTheoryTopicDetailResponse:
        max_sort_order_stmt = select(func.coalesce(func.max(Topic.sort_order), 0))
        max_sort_order = (await self.db.execute(max_sort_order_stmt)).scalar_one()
        topic = Topic(
            title=payload.title.strip(),
            subtitle=(payload.subtitle.strip() if payload.subtitle and payload.subtitle.strip() else payload.title.strip()),
            difficulty=payload.difficulty,
            color=payload.color,
            long_description=payload.longDescription,
            code_snippet=payload.codeSnippet,
            sort_order=int(max_sort_order) + 1,
        )
        self.db.add(topic)
        await self.db.commit()
        await self.db.refresh(topic)
        return AdminTheoryTopicDetailResponse(
            topic=AdminTheoryTopicItem(
                id=str(topic.id),
                title=topic.title,
                subtitle=topic.subtitle,
                difficulty=topic.difficulty,
                color=topic.color,
                longDescription=topic.long_description,
                codeSnippet=topic.code_snippet,
            )
        )

    async def update_theory_topic(
        self,
        topic_id: str,
        payload: AdminTheoryTopicUpdateRequest,
    ) -> AdminTheoryTopicDetailResponse:
        topic = await self.db.get(Topic, uuid.UUID(topic_id))
        if topic is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
        topic.subtitle = payload.subtitle
        topic.difficulty = payload.difficulty
        topic.color = payload.color
        topic.long_description = payload.longDescription
        topic.code_snippet = payload.codeSnippet
        await self.db.commit()
        await self.db.refresh(topic)
        return AdminTheoryTopicDetailResponse(
            topic=AdminTheoryTopicItem(
                id=str(topic.id),
                title=topic.title,
                subtitle=topic.subtitle,
                difficulty=topic.difficulty,
                color=topic.color,
                longDescription=topic.long_description,
                codeSnippet=topic.code_snippet,
            )
        )

    async def delete_theory_topic(self, topic_id: str) -> dict:
        topic = await self.db.get(Topic, uuid.UUID(topic_id))
        if topic is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")
        await self.db.delete(topic)
        await self.db.commit()
        return {"ok": True}

    async def create_theory_section(
        self,
        payload: AdminTheorySectionCreateRequest,
    ) -> AdminTheorySectionDetailResponse:
        topic = await self.db.get(Topic, uuid.UUID(payload.topicId))
        if topic is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")

        section = TheorySection(
            topic_id=topic.id,
            title=payload.title,
            content=payload.content,
            sort_order=payload.sortOrder,
        )
        self.db.add(section)
        await self.db.commit()
        await self.db.refresh(section)

        return AdminTheorySectionDetailResponse(section=self._map_theory_section_item(section))

    async def update_theory_section(
        self,
        section_id: str,
        payload: AdminTheorySectionUpdateRequest,
    ) -> AdminTheorySectionDetailResponse:
        section = await self._get_theory_section_or_404(section_id)
        section.title = payload.title
        section.content = payload.content
        section.sort_order = payload.sortOrder

        await self.db.commit()
        await self.db.refresh(section)
        return AdminTheorySectionDetailResponse(section=self._map_theory_section_item(section))

    async def delete_theory_section(self, section_id: str) -> dict:
        section = await self._get_theory_section_or_404(section_id)
        await self.db.delete(section)
        await self.db.commit()
        return {"ok": True}

    async def list_users(
        self,
        *,
        limit: int,
        offset: int,
        query: str | None,
    ) -> AdminUserListResponse:
        filters = []
        if query:
            like_value = f"%{query.strip()}%"
            if like_value != "%%":
                filters.append(
                    or_(
                        User.name.ilike(like_value),
                        User.email.ilike(like_value),
                    )
                )

        total_stmt = select(func.count()).select_from(User)
        if filters:
            total_stmt = total_stmt.where(*filters)
        total = (await self.db.execute(total_stmt)).scalar_one()

        stmt = select(User).order_by(User.created_at.desc()).offset(offset).limit(limit)
        if filters:
            stmt = stmt.where(*filters)
        users = (await self.db.execute(stmt)).scalars().all()
        xp_rows = await self.db.execute(
            select(UserXpEvent.user_id, func.coalesce(func.sum(UserXpEvent.delta), 0))
            .where(UserXpEvent.user_id.in_([u.id for u in users]))
            .group_by(UserXpEvent.user_id)
        )
        xp_map = {uid: int(total) for uid, total in xp_rows.all()}

        return AdminUserListResponse(
            users=[
                AdminUserListItem(
                    id=str(user.id),
                    name=user.name,
                    email=user.email,
                    level=level_state_from_total_xp(xp_map.get(user.id, 0)).level,
                    xp=level_state_from_total_xp(xp_map.get(user.id, 0)).xp,
                    created_at=self._iso(user.created_at),
                )
                for user in users
            ],
            total=total,
            limit=limit,
            offset=offset,
        )

    async def export_users(self) -> AdminUserExportResponse:
        users = (await self.db.execute(select(User).order_by(User.created_at.asc()))).scalars().all()
        xp_rows = await self.db.execute(
            select(UserXpEvent.user_id, func.coalesce(func.sum(UserXpEvent.delta), 0))
            .where(UserXpEvent.user_id.in_([u.id for u in users]))
            .group_by(UserXpEvent.user_id)
        )
        xp_map = {uid: int(total) for uid, total in xp_rows.all()}
        return AdminUserExportResponse(
            users=[
                AdminUserExportItem(
                    name=user.name,
                    email=user.email,
                    passwordHash=user.password_hash,
                    level=level_state_from_total_xp(xp_map.get(user.id, 0)).level,
                    xp=level_state_from_total_xp(xp_map.get(user.id, 0)).xp,
                    nextLevelXp=level_state_from_total_xp(xp_map.get(user.id, 0)).next_level_xp,
                )
                for user in users
            ]
        )

    async def import_users(self, payload: AdminUserImportRequest) -> dict:
        imported = 0
        for item in payload.users:
            user = (
                await self.db.execute(select(User).where(User.email == item.email).limit(1))
            ).scalar_one_or_none()
            if user is None:
                user = User(email=item.email, name=item.name, password_hash="")
                self.db.add(user)
                await self.db.flush()

            user.name = item.name
            user.password_hash = item.passwordHash or hash_password(item.password or "")
            await self.db.execute(delete(UserXpEvent).where(UserXpEvent.user_id == user.id))
            self.db.add(
                UserXpEvent(
                    user_id=user.id,
                    delta=total_xp_from_level_state(item.level, item.xp),
                    reason="admin_import",
                    created_at=datetime.utcnow(),
                )
            )
            imported += 1

        await self.db.commit()
        return {"ok": True, "imported": imported}

    async def get_user_detail(self, user_id: str) -> AdminUserDetailResponse:
        user_uuid = uuid.UUID(user_id)
        user = await self.db.get(User, user_uuid)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        progress_stmt = (
            select(UserTopicProgress, Topic.title)
            .join(Topic, Topic.id == UserTopicProgress.topic_id)
            .where(UserTopicProgress.user_id == user_uuid)
            .order_by(Topic.title.asc())
        )
        progress_rows = (await self.db.execute(progress_stmt)).all()

        solved_stmt = (
            select(Task.topic_id, func.count(func.distinct(TaskAttempt.task_id)))
            .join(Task, Task.id == TaskAttempt.task_id)
            .where(
                TaskAttempt.user_id == user_uuid,
                TaskAttempt.success.is_(True),
            )
            .group_by(Task.topic_id)
        )
        solved_counts = {topic_id: count for topic_id, count in (await self.db.execute(solved_stmt)).all()}
        total_stmt = select(Task.topic_id, func.count(Task.id)).group_by(Task.topic_id)
        total_counts = {topic_id: count for topic_id, count in (await self.db.execute(total_stmt)).all()}

        achievements_stmt = (
            select(
                Achievement.title,
                func.count(UserAchievement.id) > 0,
            )
            .outerjoin(
                UserAchievement,
                (UserAchievement.achievement_id == Achievement.id) & (UserAchievement.user_id == user_uuid),
            )
            .group_by(Achievement.id, Achievement.title)
            .order_by(Achievement.title.asc())
        )
        achievements = (await self.db.execute(achievements_stmt)).all()

        recent_activity_start_date = datetime.utcnow().date() - timedelta(days=4)
        activity_stmt = (
            select(
                func.date(TaskAttempt.created_at),
                func.sum(case((TaskAttempt.success.is_(True), 1), else_=0)),
                func.sum(case((TaskAttempt.success.is_(False), 1), else_=0)),
            )
            .where(
                TaskAttempt.user_id == user_uuid,
                TaskAttempt.created_at >= recent_activity_start_date,
            )
            .group_by(func.date(TaskAttempt.created_at))
            .order_by(func.date(TaskAttempt.created_at).desc())
            .limit(5)
        )
        activities = (await self.db.execute(activity_stmt)).all()

        notifications_stmt = (
            select(Notification)
            .where(Notification.user_id == user_uuid)
            .order_by(Notification.created_at.desc())
            .limit(20)
        )
        notifications = (await self.db.execute(notifications_stmt)).scalars().all()

        total_xp = int(
            await self.db.scalar(
                select(func.coalesce(func.sum(UserXpEvent.delta), 0)).where(UserXpEvent.user_id == user_uuid)
            )
            or 0
        )
        lvl = level_state_from_total_xp(total_xp)
        return AdminUserDetailResponse(
            user=AdminUserDetail(
                id=str(user.id),
                name=user.name,
                email=user.email,
                level=lvl.level,
                xp=lvl.xp,
                nextLevelXp=lvl.next_level_xp,
                created_at=self._iso(user.created_at),
                topicProgress=[
                    AdminUserTopicProgressItem(
                        topicTitle=topic_title,
                        status=(
                            "completed"
                            if total_counts.get(row.topic_id, 0) > 0
                            and solved_counts.get(row.topic_id, 0) >= total_counts.get(row.topic_id, 0)
                            else "active"
                        ),
                        solvedCount=solved_counts.get(row.topic_id, 0),
                        errorCount=0,
                    )
                    for row, topic_title in progress_rows
                ],
                achievements=[
                    AdminUserAchievementItem(title=title, unlocked=bool(unlocked))
                    for title, unlocked in achievements
                ],
                recentActivity=[
                    AdminUserDailyActivityItem(
                        date=activity_date.isoformat(),
                        successCount=int(success_count or 0),
                        errorCount=int(error_count or 0),
                    )
                    for activity_date, success_count, error_count in activities
                ],
                recentNotifications=[
                    AdminUserNotificationItem(
                        title=notification.title,
                        type=notification.type,
                        read=notification.read,
                        createdAt=self._iso(notification.created_at),
                    )
                    for notification in notifications
                ],
            )
        )

    async def update_task(self, task_id: str, payload: AdminTaskUpdateRequest) -> AdminTaskDetailResponse:
        task = await self._get_task_or_404(task_id)
        topic = await self.db.get(Topic, uuid.UUID(payload.topicId))
        if topic is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")

        task.title = payload.title
        task.description = payload.description
        task.difficulty = payload.difficulty
        task.starter_code = payload.starterCode
        task.topic_id = topic.id

        await self.db.commit()
        task = await self._get_task_or_404(task_id)
        return AdminTaskDetailResponse(task=self._map_task_detail(task))

    async def create_task(self, payload: AdminTaskCreateWithRelationsRequest) -> AdminTaskDetailResponse:
        topic = await self.db.get(Topic, uuid.UUID(payload.topicId))
        if topic is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Topic not found")

        task = Task(
            topic_id=topic.id,
            title=payload.title,
            description=payload.description,
            difficulty=payload.difficulty,
            starter_code=payload.starterCode,
        )
        self.db.add(task)
        await self.db.flush()

        for item in payload.examples:
            self.db.add(
                TaskExample(
                    task_id=task.id,
                    input=item.input,
                    output=item.output,
                    hidden=item.hidden,
                    sort_order=item.sortOrder,
                )
            )

        self.db.add(
            TaskSolution(
                task_id=task.id,
                code=payload.solution.code,
                author=payload.solution.author,
                description=payload.solution.description,
            )
        )

        await self.db.commit()
        task = await self._get_task_or_404(str(task.id))
        return AdminTaskDetailResponse(task=self._map_task_detail(task))

    async def create_user(self, payload: AdminUserCreateRequest) -> AdminUserDetailResponse:
        existing = await self.db.execute(select(User).where(User.email == str(payload.email)))
        if existing.scalar_one_or_none() is not None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")

        user = User(
            name=payload.name,
            email=str(payload.email),
            password_hash=hash_password(payload.password),
        )
        self.db.add(user)
        await self.db.flush()
        initial_total_xp = total_xp_from_level_state(payload.level or 1, payload.xp if payload.xp is not None else 0)
        self.db.add(
            UserXpEvent(
                user_id=user.id,
                delta=initial_total_xp,
                reason="admin_create",
                created_at=datetime.utcnow(),
            )
        )
        await self.db.commit()
        await self.db.refresh(user)

        lvl = level_state_from_total_xp(initial_total_xp)
        return AdminUserDetailResponse(
            user=AdminUserDetail(
                id=str(user.id),
                name=user.name,
                email=user.email,
                level=lvl.level,
                xp=lvl.xp,
                nextLevelXp=lvl.next_level_xp,
                created_at=self._iso(user.created_at),
                topicProgress=[],
                achievements=[],
                recentActivity=[],
                recentNotifications=[],
            )
        )

    async def update_user(self, user_id: str, payload: AdminUserUpdateRequest) -> AdminUserDetailResponse:
        user_uuid = uuid.UUID(user_id)
        user = await self.db.get(User, user_uuid)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

        user.name = payload.name
        await self.db.execute(delete(UserXpEvent).where(UserXpEvent.user_id == user.id))
        self.db.add(
            UserXpEvent(
                user_id=user.id,
                delta=total_xp_from_level_state(payload.level, payload.xp),
                reason="admin_update",
                created_at=datetime.utcnow(),
            )
        )

        await self.db.commit()
        return await self.get_user_detail(user_id)

    async def delete_user(self, user_id: str) -> dict:
        user_uuid = uuid.UUID(user_id)
        user = await self.db.get(User, user_uuid)
        if user is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
        await self.db.delete(user)
        await self.db.commit()
        return {"ok": True}

    async def replace_examples(
        self,
        task_id: str,
        payload: AdminTaskExamplesUpdateRequest,
    ) -> AdminTaskDetailResponse:
        task = await self._get_task_or_404(task_id)
        existing_by_id = {str(example.id): example for example in task.examples}
        kept_ids: set[str] = set()

        for item in payload.examples:
            if item.id:
                example = existing_by_id.get(item.id)
                if example is None:
                    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Example not found: {item.id}")
                kept_ids.add(item.id)
            else:
                example = TaskExample(task_id=task.id)
                self.db.add(example)
            example.input = item.input
            example.output = item.output
            example.hidden = item.hidden
            example.sort_order = item.sortOrder

        for example in task.examples:
            if str(example.id) not in kept_ids:
                await self.db.delete(example)

        await self.db.flush()
        await self.db.commit()
        task = await self._get_task_or_404(task_id)
        return AdminTaskDetailResponse(task=self._map_task_detail(task))

    async def delete_task(self, task_id: str) -> dict:
        task = await self._get_task_or_404(task_id)
        await self.db.delete(task)
        await self.db.commit()
        return {"ok": True}

    async def replace_solution(
        self,
        task_id: str,
        payload: AdminTaskSolutionUpdateRequest,
    ) -> AdminTaskDetailResponse:
        task = await self._get_task_or_404(task_id)
        solution = task.solution
        incoming = payload.solution
        if incoming.id and solution and str(solution.id) != incoming.id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Solution not found: {incoming.id}")
        if solution is None:
            solution = TaskSolution(task_id=task.id)
            self.db.add(solution)

        solution.code = incoming.code
        solution.author = incoming.author
        solution.description = incoming.description

        await self.db.flush()
        await self.db.commit()
        task = await self._get_task_or_404(task_id)
        return AdminTaskDetailResponse(task=self._map_task_detail(task))

    async def _get_task_or_404(self, task_id: str) -> Task:
        stmt = (
            select(Task)
            .options(
                selectinload(Task.topic),
                selectinload(Task.examples),
                selectinload(Task.solution),
            )
            .where(Task.id == uuid.UUID(task_id))
        )
        task = (await self.db.execute(stmt)).scalar_one_or_none()
        if task is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
        return task

    async def _get_theory_section_or_404(self, section_id: str) -> TheorySection:
        section = await self.db.get(TheorySection, uuid.UUID(section_id))
        if section is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Theory section not found")
        return section

    def _map_task_detail(self, task: Task) -> AdminTaskDetail:
        examples = sorted(task.examples, key=lambda item: item.sort_order)
        if task.solution is None:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Task has no PEP8 solution")
        return AdminTaskDetail(
            id=str(task.id),
            title=task.title,
            description=task.description,
            difficulty=task.difficulty,
            starterCode=task.starter_code,
            topicId=str(task.topic_id),
            topicTitle=task.topic.title if task.topic else "",
            examples=[
                AdminTaskExampleItem(
                    id=str(example.id),
                    input=example.input,
                    output=example.output,
                    hidden=example.hidden,
                    sortOrder=example.sort_order,
                )
                for example in examples
            ],
            solution=AdminTaskSolutionItem(
                id=str(task.solution.id),
                code=task.solution.code,
                author=task.solution.author,
                description=task.solution.description,
            ),
        )

    @staticmethod
    def _map_theory_section_item(section: TheorySection) -> AdminTheorySectionItem:
        return AdminTheorySectionItem(
            id=str(section.id),
            topicId=str(section.topic_id),
            title=section.title,
            content=section.content,
            sortOrder=section.sort_order,
        )

    @staticmethod
    def _iso(value: datetime | None) -> str | None:
        if value is None:
            return None
        return value.isoformat()
