from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.cache import get_or_set_model, user_cache_key
from app.models.task_attempt import TaskAttempt
from app.models.user import User
from app.schemas.dashboard import DailyActivityResponse, DashboardResponse, ReviewItemResponse
from app.services.reviews import ReviewService
from app.utils.constants import WEEKDAY_NAMES_RU


class DashboardService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_dashboard(self, user: User) -> DashboardResponse:
        key = user_cache_key(user.id, "dashboard")

        async def _load() -> DashboardResponse:
            review_service = ReviewService(self.db)
            review_res = await review_service.list_reviews(user=user, limit=3, offset=0)
            reviews = [
                ReviewItemResponse(
                    id=r.id,
                    topic=r.topic,
                    priority=r.priority,
                    reason=r.reason,
                )
                for r in review_res.reviews
            ]

            today = date.today()
            week_start = today - timedelta(days=today.weekday())
            week_dates = [week_start + timedelta(days=i) for i in range(7)]

            activity_result = await self.db.execute(
                select(func.date(TaskAttempt.created_at), func.count())
                .where(
                    TaskAttempt.user_id == user.id,
                    TaskAttempt.created_at >= week_dates[0],
                    TaskAttempt.created_at < (week_dates[-1] + timedelta(days=1)),
                )
                .group_by(func.date(TaskAttempt.created_at))
            )
            activity_map = {row_date: int(count) for row_date, count in activity_result.all()}

            weekly = []
            for d in week_dates:
                weekly.append(
                    DailyActivityResponse(
                        day=WEEKDAY_NAMES_RU[d.weekday()],
                        value=activity_map.get(d, 0),
                        isToday=d == today,
                    )
                )

            return DashboardResponse(reviewItems=reviews, weeklyActivity=weekly)

        cached = await get_or_set_model(key, DashboardResponse, 45, _load)
        return DashboardResponse.model_validate(cached)
