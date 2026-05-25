import asyncio
import calendar
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import daily_tasks_cache_key, get_or_set_model, seconds_until_next_local_midnight
from app.models.daily_task import DailyTaskItem
from app.models.task_attempt import TaskAttempt
from app.models.user import User
from app.schemas.activity import CalendarResponse, DailyTaskItemResponse, DailyTaskResponse
from app.services.daily_task_generation import ensure_daily_task_exists
from app.utils.constants import MONTH_NAMES_RU


class ActivityService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_activity_calendar(
        self, user: User, month: int, year: int
    ) -> CalendarResponse:
        today = date.today()
        req_month = month if 1 <= month <= 12 else today.month
        req_year = year if year > 0 else today.year

        first_day = date(req_year, req_month, 1)
        days_in_month = calendar.monthrange(req_year, req_month)[1]
        last_day = date(req_year, req_month, days_in_month)

        result = await self.db.execute(
            select(func.date(TaskAttempt.created_at))
            .where(
                TaskAttempt.user_id == user.id,
                TaskAttempt.created_at >= first_day,
                TaskAttempt.created_at < (last_day + timedelta(days=1)),
            )
            .group_by(func.date(TaskAttempt.created_at))
        )
        active_days = sorted(row[0].day for row in result.all())

        today_num = today.day if (today.year == req_year and today.month == req_month) else 0

        return CalendarResponse(
            month=MONTH_NAMES_RU[req_month],
            year=req_year,
            monthNumber=req_month,
            activeDays=active_days,
            today=today_num,
            daysInMonth=days_in_month,
        )

    async def get_daily_task(self, user: User) -> DailyTaskResponse:
        today = date.today()
        cache_key = daily_tasks_cache_key(today)
        ttl_seconds = seconds_until_next_local_midnight()

        async def _load() -> DailyTaskResponse:
            ensure_result = await ensure_daily_task_exists(self.db, day=today)

            daily_items: list[DailyTaskItem] = []
            retries = 3 if ensure_result.status == "lock_denied" else 1
            for attempt in range(retries):
                row = await self.db.execute(
                    select(DailyTaskItem).where(DailyTaskItem.date == today).order_by(DailyTaskItem.task_id)
                )
                daily_items = row.scalars().all()
                if daily_items:
                    break
                if attempt < retries - 1:
                    await asyncio.sleep(0.2)

            if not daily_items:
                return DailyTaskResponse(
                    tasks=[],
                    available=False,
                )

            tasks: list[DailyTaskItemResponse] = []
            for daily in daily_items:
                await self.db.refresh(daily, ["task"])
                await self.db.refresh(daily.task, ["topic"])
                tasks.append(
                    DailyTaskItemResponse(
                        taskId=str(daily.task.id),
                        taskTitle=daily.task.title,
                        topicId=str(daily.task.topic_id),
                        topicTitle=daily.task.topic.title,
                    )
                )

            return DailyTaskResponse(
                tasks=tasks,
                available=True,
            )

        cached = await get_or_set_model(cache_key, DailyTaskResponse, ttl_seconds, _load)
        return DailyTaskResponse.model_validate(cached)
