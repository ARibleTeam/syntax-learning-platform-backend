from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.schemas.admin import (
    AdminTaskExportResponse,
    AdminTaskImportRequest,
    AdminTaskCreateWithRelationsRequest,
    AdminTheoryExportResponse,
    AdminTheoryImportRequest,
    AdminTheoryTopicCreateRequest,
    AdminTheoryTopicDetailResponse,
    AdminTheoryTopicListResponse,
    AdminTheoryTopicUpdateRequest,
    AdminUserDetailResponse,
    AdminUserExportResponse,
    AdminUserImportRequest,
    AdminUserCreateRequest,
    AdminUserUpdateRequest,
    AdminUserListResponse,
    AdminTaskDetailResponse,
    AdminTaskExamplesUpdateRequest,
    AdminTaskListResponse,
    AdminTaskSolutionUpdateRequest,
    AdminTaskUpdateRequest,
    AdminTheorySectionCreateRequest,
    AdminTheorySectionDetailResponse,
    AdminTheorySectionListResponse,
    AdminTheorySectionUpdateRequest,
)
from app.services.admin import AdminService
from app.utils.dependencies import get_admin_user

router = APIRouter(prefix="/admin", tags=["Admin"])


def get_admin_service(db: AsyncSession = Depends(get_db)) -> AdminService:
    return AdminService(db)


@router.get("/tasks", response_model=AdminTaskListResponse)
async def list_admin_tasks(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    topicId: str | None = Query(None),
    query: str | None = Query(None),
    sortBy: str = Query("title", pattern="^(title|difficulty)$"),
    sortDir: str = Query("asc", pattern="^(asc|desc)$"),
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.list_tasks(
        limit=limit,
        offset=offset,
        topic_id=topicId,
        query=query,
        sort_by=sortBy,
        sort_dir=sortDir,
    )


@router.get("/tasks/{task_id}", response_model=AdminTaskDetailResponse)
async def get_admin_task(
    task_id: str,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.get_task_detail(task_id)


@router.get("/export/tasks", response_model=AdminTaskExportResponse)
async def export_admin_tasks(
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.export_tasks()


@router.post("/import/tasks")
async def import_admin_tasks(
    body: AdminTaskImportRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.import_tasks(body)


@router.get("/users", response_model=AdminUserListResponse)
async def list_admin_users(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    query: str | None = Query(None),
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.list_users(limit=limit, offset=offset, query=query)


@router.get("/export/users", response_model=AdminUserExportResponse)
async def export_admin_users(
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.export_users()


@router.post("/import/users")
async def import_admin_users(
    body: AdminUserImportRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.import_users(body)


@router.get("/theory-sections", response_model=AdminTheorySectionListResponse)
async def list_admin_theory_sections(
    topicId: str = Query(...),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.list_theory_sections(limit=limit, offset=offset, topic_id=topicId)


@router.get("/topics/theory", response_model=AdminTheoryTopicListResponse)
async def list_admin_theory_topics(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    query: str | None = Query(None),
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.list_theory_topics(limit=limit, offset=offset, query=query)


@router.get("/export/theory", response_model=AdminTheoryExportResponse)
async def export_admin_theory(
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.export_theory()


@router.post("/import/theory")
async def import_admin_theory(
    body: AdminTheoryImportRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.import_theory(body)


@router.post("/topics/theory", response_model=AdminTheoryTopicDetailResponse)
async def create_admin_theory_topic(
    body: AdminTheoryTopicCreateRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.create_theory_topic(body)


@router.get("/topics/{topic_id}/theory", response_model=AdminTheoryTopicDetailResponse)
async def get_admin_theory_topic(
    topic_id: str,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.get_theory_topic_detail(topic_id)


@router.put("/topics/{topic_id}/theory", response_model=AdminTheoryTopicDetailResponse)
async def update_admin_theory_topic(
    topic_id: str,
    body: AdminTheoryTopicUpdateRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.update_theory_topic(topic_id, body)


@router.delete("/topics/{topic_id}/theory")
async def delete_admin_theory_topic(
    topic_id: str,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.delete_theory_topic(topic_id)


@router.post("/theory-sections", response_model=AdminTheorySectionDetailResponse)
async def create_admin_theory_section(
    body: AdminTheorySectionCreateRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.create_theory_section(body)


@router.put("/theory-sections/{section_id}", response_model=AdminTheorySectionDetailResponse)
async def update_admin_theory_section(
    section_id: str,
    body: AdminTheorySectionUpdateRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.update_theory_section(section_id, body)


@router.delete("/theory-sections/{section_id}")
async def delete_admin_theory_section(
    section_id: str,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.delete_theory_section(section_id)


@router.get("/users/{user_id}", response_model=AdminUserDetailResponse)
async def get_admin_user_detail(
    user_id: str,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.get_user_detail(user_id)


@router.post("/users", response_model=AdminUserDetailResponse)
async def create_admin_user(
    body: AdminUserCreateRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.create_user(body)


@router.put("/users/{user_id}", response_model=AdminUserDetailResponse)
async def update_admin_user(
    user_id: str,
    body: AdminUserUpdateRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.update_user(user_id, body)


@router.delete("/users/{user_id}")
async def delete_admin_user(
    user_id: str,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.delete_user(user_id)


@router.put("/tasks/{task_id}", response_model=AdminTaskDetailResponse)
async def update_admin_task(
    task_id: str,
    body: AdminTaskUpdateRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.update_task(task_id, body)


@router.post("/tasks", response_model=AdminTaskDetailResponse)
async def create_admin_task(
    body: AdminTaskCreateWithRelationsRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.create_task(body)


@router.delete("/tasks/{task_id}")
async def delete_admin_task(
    task_id: str,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.delete_task(task_id)


@router.put("/tasks/{task_id}/examples", response_model=AdminTaskDetailResponse)
async def update_admin_task_examples(
    task_id: str,
    body: AdminTaskExamplesUpdateRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.replace_examples(task_id, body)


@router.put("/tasks/{task_id}/solution", response_model=AdminTaskDetailResponse)
async def update_admin_task_solution(
    task_id: str,
    body: AdminTaskSolutionUpdateRequest,
    _: User = Depends(get_admin_user),
    service: AdminService = Depends(get_admin_service),
):
    return await service.replace_solution(task_id, body)
