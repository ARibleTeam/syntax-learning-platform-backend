from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.schemas.topic import TopicResponse, TopicListResponse, TheorySectionResponse
from app.utils.dependencies import get_current_user
from app.services.topics import TopicService

router = APIRouter(prefix="/topics", tags=["Topics"])


def get_topic_service(db: AsyncSession = Depends(get_db)) -> TopicService:
    return TopicService(db)


@router.get(
    "",
    response_model=TopicListResponse,
    summary="Получить список тем",
    description=(
        "Возвращает список всех тем с прогрессом пользователя по задачам в каждой теме. "
        "Теоретические материалы (theorySections) в этом списке не загружаются для уменьшения объёма данных; "
        "подробная теория запрашивается отдельным вызовом GET /topics/{topic_id}."
    ),
)
async def list_topics(
    limit: int = Query(100, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    service: TopicService = Depends(get_topic_service),
):
    return await service.list_topics_for_user(user, limit, offset)


@router.get(
    "/{topic_id}",
    response_model=TopicResponse,
    summary="Получить детальную информацию о теме",
    description=(
        "Возвращает полную информацию о выбранной теме: заголовок, подзаголовок, теги, цвет, сложность, "
        "прогресс пользователя, а также теоретические разделы (theorySections) и статистику решённых задач."
    ),
)
async def get_topic(
    topic_id: str,
    user: User = Depends(get_current_user),
    service: TopicService = Depends(get_topic_service),
):
    return await service.get_topic_for_user(user, topic_id)
