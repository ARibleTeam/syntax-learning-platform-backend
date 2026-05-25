from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.schemas.activity import CalendarResponse, DailyTaskResponse
from app.services.activity import ActivityService
from app.utils.dependencies import get_current_user

router = APIRouter(tags=["Activity"])


def get_activity_service(db: AsyncSession = Depends(get_db)) -> ActivityService:
    return ActivityService(db)


@router.get("/activity/calendar", response_model=CalendarResponse)
async def get_activity_calendar(
    user: User = Depends(get_current_user),
    service: ActivityService = Depends(get_activity_service),
    month: int = Query(0, ge=0, le=12),
    year: int = Query(0, ge=0),
):
    return await service.get_activity_calendar(user, month, year)


@router.get("/daily-task", response_model=DailyTaskResponse)
async def get_daily_task(
    user: User = Depends(get_current_user),
    service: ActivityService = Depends(get_activity_service),
):
    return await service.get_daily_task(user)
