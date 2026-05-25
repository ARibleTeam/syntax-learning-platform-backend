from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.schemas.user import (
    AchievementsResponse,
    HeatmapResponse,
    StreakResponse,
    TopicStatsResponse,
    UserMeResponse,
    UserStatsResponse,
    WeeklyActivityResponse,
)
from app.services.users import UserService
from app.utils.dependencies import get_current_user

router = APIRouter(prefix="/user", tags=["User"])


def get_user_service(db: AsyncSession = Depends(get_db)) -> UserService:
    return UserService(db)


@router.get("/me", response_model=UserMeResponse)
async def get_me(
    user: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
):
    return await service.get_me(user)


@router.get("/stats", response_model=UserStatsResponse)
async def get_stats(
    user: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
):
    return await service.get_stats(user)


@router.get("/activity/weekly", response_model=WeeklyActivityResponse)
async def get_weekly_activity(
    user: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
):
    return await service.get_weekly_activity(user)


@router.get("/activity/heatmap", response_model=HeatmapResponse)
async def get_heatmap(
    weeks: int = 26,
    user: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
):
    return await service.get_heatmap(user, weeks)


@router.get("/topics/stats", response_model=TopicStatsResponse)
async def get_topic_stats(
    user: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
):
    return await service.get_topic_stats(user)


@router.get("/streak", response_model=StreakResponse)
async def get_streak(
    user: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
):
    return await service.get_streak(user)


@router.get("/achievements", response_model=AchievementsResponse)
async def get_achievements(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    service: UserService = Depends(get_user_service),
):
    return await service.get_achievements(user, limit, offset)


# Обновление профиля отключено (нет сценария в UI). Реализация: UserService.update_profile
# @router.put("/profile", response_model=UserMeResponse)
# async def update_profile(
#     body: UpdateProfileRequest,
#     user: User = Depends(get_current_user),
#     service: UserService = Depends(get_user_service),
# ):
#     return await service.update_profile(user, body)
