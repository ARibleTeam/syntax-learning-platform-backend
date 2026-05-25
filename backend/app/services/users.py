import uuid
from datetime import date, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import get_or_set_model, user_cache_key
from app.models.achievement import Achievement, UserAchievement
from app.models.task_attempt import TaskAttempt
from app.models.task import Task
from app.models.topic import Topic
from app.models.user import User
from app.models.user_xp_event import UserXpEvent
from app.schemas.user import (
    AchievementItem,
    AchievementsResponse,
    DifficultyStatItem,
    HeatmapDay,
    HeatmapResponse,
    StreakResponse,
    TopicStatItem,
    TopicStatsResponse,
    UpdateProfileRequest,
    UserMeResponse,
    UserProfileData,
    UserStatsData,
    UserStatsResponse,
    WeeklyActivityDay,
    WeeklyActivityResponse,
)
from app.utils.constants import WEEKDAY_NAMES_RU
from app.utils.progression import level_state_from_total_xp
from app.utils.task_counts import count_tasks_by_topic_ids


class UserService:
    def __init__(self, db: AsyncSession):
        self.db = db

    @staticmethod
    def _build_user_data(user: User, *, total_xp: int) -> UserProfileData:
        lvl = level_state_from_total_xp(total_xp)
        return UserProfileData(
            id=str(user.id),
            name=user.name,
            email=user.email,
            level=lvl.level,
            xp=lvl.xp,
            nextLevelXp=lvl.next_level_xp,
            daysOnPlatform=user.days_on_platform,
        )

    async def _get_total_xp(self, user_id: uuid.UUID) -> int:
        total = await self.db.scalar(
            select(func.coalesce(func.sum(UserXpEvent.delta), 0)).where(UserXpEvent.user_id == user_id)
        )
        return int(total or 0)

    async def _get_solved_by_topic(self, user_id: uuid.UUID) -> dict:
        result = await self.db.execute(
            select(Task.topic_id, func.count(func.distinct(TaskAttempt.task_id)))
            .join(TaskAttempt, TaskAttempt.task_id == Task.id)
            .where(TaskAttempt.user_id == user_id, TaskAttempt.success.is_(True))
            .group_by(Task.topic_id)
        )
        return dict(result.all())

    async def _get_error_by_topic(self, user_id: uuid.UUID) -> dict:
        result = await self.db.execute(
            select(Task.topic_id, func.count())
            .join(TaskAttempt, TaskAttempt.task_id == Task.id)
            .where(TaskAttempt.user_id == user_id, TaskAttempt.success.is_(False))
            .group_by(Task.topic_id)
        )
        return dict(result.all())

    async def get_me(self, user: User) -> UserMeResponse:
        return UserMeResponse(user=self._build_user_data(user, total_xp=await self._get_total_xp(user.id)))

    async def get_stats(self, user: User) -> UserStatsResponse:
        key = user_cache_key(user.id, "user_stats")

        async def _load() -> UserStatsResponse:
            topics_result = await self.db.execute(select(Topic))
            topics = topics_result.scalars().all()
            solved_map = await self._get_solved_by_topic(user.id)
            error_map = await self._get_error_by_topic(user.id)
            task_counts = await count_tasks_by_topic_ids(self.db, [t.id for t in topics])

            total_solved = 0
            total_questions = 0
            total_errors = 0
            difficulty_stats: dict[str, dict[str, int]] = {
                "Easy": {"solved": 0, "total": 0},
                "Medium": {"solved": 0, "total": 0},
                "Hard": {"solved": 0, "total": 0},
            }

            for topic in topics:
                solved = solved_map.get(topic.id, 0)
                errors = error_map.get(topic.id, 0)
                n_tasks = task_counts.get(topic.id, 0)
                total_solved += solved
                total_questions += n_tasks
                total_errors += errors

                diff = topic.difficulty or "Easy"
                if diff in difficulty_stats:
                    difficulty_stats[diff]["solved"] += solved
                    difficulty_stats[diff]["total"] += n_tasks

            total_attempts = total_solved + total_errors
            success_rate = round((total_solved / total_attempts) * 100) if total_attempts > 0 else 0

            return UserStatsResponse(
                stats=UserStatsData(
                    totalSolved=total_solved,
                    totalQuestions=total_questions,
                    totalErrors=total_errors,
                    successRate=success_rate,
                    difficultyStats={k: DifficultyStatItem(**v) for k, v in difficulty_stats.items()},
                )
            )

        cached = await get_or_set_model(key, UserStatsResponse, 60, _load)
        return UserStatsResponse.model_validate(cached)

    async def get_weekly_activity(self, user: User) -> WeeklyActivityResponse:
        today = date.today()
        week_start = today - timedelta(days=today.weekday())
        week_dates = [week_start + timedelta(days=i) for i in range(7)]

        result = await self.db.execute(
            select(func.date(TaskAttempt.created_at), func.count())
            .where(
                TaskAttempt.user_id == user.id,
                TaskAttempt.created_at >= week_dates[0],
                TaskAttempt.created_at < (week_dates[-1] + timedelta(days=1)),
            )
            .group_by(func.date(TaskAttempt.created_at))
        )
        activity_map = {row_date: int(count) for row_date, count in result.all()}

        activities = []
        for d in week_dates:
            value = activity_map.get(d, 0)
            activities.append(
                WeeklyActivityDay(
                    day=WEEKDAY_NAMES_RU[d.weekday()],
                    value=value,
                    isToday=d == today,
                )
            )

        return WeeklyActivityResponse(activities=activities)

    async def get_heatmap(self, user: User, weeks: int) -> HeatmapResponse:
        key = user_cache_key(user.id, "heatmap", weeks=weeks)

        async def _load() -> HeatmapResponse:
            total_days = weeks * 7
            start_date = date.today() - timedelta(days=total_days - 1)

            result = await self.db.execute(
                select(
                    func.date(TaskAttempt.created_at),
                    func.count().label("total"),
                    func.sum(case((TaskAttempt.success.is_(True), 1), else_=0)).label("success"),
                    func.sum(case((TaskAttempt.success.is_(False), 1), else_=0)).label("error"),
                )
                .where(
                    TaskAttempt.user_id == user.id,
                    TaskAttempt.created_at >= start_date,
                )
                .group_by(func.date(TaskAttempt.created_at))
                .order_by(func.date(TaskAttempt.created_at))
            )
            records = {r[0]: r for r in result.all()}

            activities = []
            for i in range(total_days):
                d = start_date + timedelta(days=i)
                rec = records.get(d)
                total = int(rec[1]) if rec else 0
                level = min(total, 4)
                activities.append(
                    HeatmapDay(
                        date=d.isoformat(),
                        level=level,
                        success=int(rec[2]) if rec else 0,
                        error=int(rec[3]) if rec else 0,
                    )
                )

            return HeatmapResponse(
                activities=activities,
                period=(
                    f"Последние {weeks // 4} месяцев" if weeks >= 4 else f"Последние {weeks} недель"
                ),
            )

        cached = await get_or_set_model(key, HeatmapResponse, 120, _load)
        return HeatmapResponse.model_validate(cached)

    async def get_topic_stats(self, user: User) -> TopicStatsResponse:
        key = user_cache_key(user.id, "topic_stats")

        async def _load() -> TopicStatsResponse:
            topics_result = await self.db.execute(select(Topic).order_by(Topic.sort_order.asc(), Topic.title.asc()))
            topics = topics_result.scalars().all()
            solved_map = await self._get_solved_by_topic(user.id)
            error_map = await self._get_error_by_topic(user.id)
            task_counts = await count_tasks_by_topic_ids(self.db, [t.id for t in topics])

            topic_stats = [
                TopicStatItem(
                    topicId=str(topic.id),
                    topicTitle=topic.title,
                    topicColor=topic.color,
                    progress=solved_map.get(topic.id, 0),
                    total=task_counts.get(topic.id, 0),
                    solvedCount=solved_map.get(topic.id, 0),
                    errorCount=error_map.get(topic.id, 0),
                )
                for topic in topics
            ]

            return TopicStatsResponse(topicStats=topic_stats)

        cached = await get_or_set_model(key, TopicStatsResponse, 60, _load)
        return TopicStatsResponse.model_validate(cached)

    async def get_streak(self, user: User) -> StreakResponse:
        key = user_cache_key(user.id, "streak")

        async def _load() -> StreakResponse:
            result = await self.db.execute(
                select(func.date(TaskAttempt.created_at))
                .where(
                    TaskAttempt.user_id == user.id,
                )
                .group_by(func.date(TaskAttempt.created_at))
                .order_by(func.date(TaskAttempt.created_at).desc())
            )
            active_days = [row[0] for row in result.all()]

            if not active_days:
                return StreakResponse(streakDays=0, lastActivityDate=None)

            last_date = active_days[0]
            streak = 0
            expected = date.today()

            if last_date < expected - timedelta(days=1):
                return StreakResponse(streakDays=0, lastActivityDate=last_date.isoformat())

            active_set = set(active_days)
            while expected in active_set:
                streak += 1
                expected -= timedelta(days=1)

            return StreakResponse(streakDays=streak, lastActivityDate=last_date.isoformat())

        cached = await get_or_set_model(key, StreakResponse, 60, _load)
        return StreakResponse.model_validate(cached)

    async def get_achievements(
        self, user: User, limit: int, offset: int
    ) -> AchievementsResponse:
        total_q = await self.db.execute(select(func.count()).select_from(Achievement))
        total = total_q.scalar() or 0

        result = await self.db.execute(select(Achievement).offset(offset).limit(limit))
        all_achievements = result.scalars().all()

        ua_result = await self.db.execute(
            select(UserAchievement).where(UserAchievement.user_id == user.id)
        )
        unlocked_ids = {ua.achievement_id for ua in ua_result.scalars().all()}

        items = [
            AchievementItem(
                id=str(a.id),
                title=a.title,
                description=a.description,
                iconUrl=a.icon_url,
                unlocked=a.id in unlocked_ids,
            )
            for a in all_achievements
        ]

        return AchievementsResponse(achievements=items, total=total)

    async def update_profile(self, user: User, body: UpdateProfileRequest) -> UserMeResponse:
        if body.name is not None:
            user.name = body.name

        self.db.add(user)
        await self.db.flush()

        return UserMeResponse(user=self._build_user_data(user, total_xp=await self._get_total_xp(user.id)))
