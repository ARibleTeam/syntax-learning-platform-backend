from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.user import User
from app.schemas.task import (
    AnalyzeRequest,
    AnalyzeResponse,
    ChatHistoryResponse,
    ChatRequest,
    ChatResponse,
    QuickTestRequest,
    QuickTestResponse,
    RunCodeRequest,
    RunCodeResponse,
    SaveCodeRequest,
    SaveCodeResponse,
    SavedCodeGetResponse,
    SolutionResponse,
    SubmitCodeRequest,
    SubmitCodeResponse,
    TaskDetailResponse,
    TaskListResponse,
    TimerPauseResponse,
    TimerResponse,
    TimerStartResponse,
)
from app.services.tasks import TaskService
from app.utils.dependencies import get_current_user

router = APIRouter(tags=["Tasks"])


def get_task_service(db: AsyncSession = Depends(get_db)) -> TaskService:
    return TaskService(db)


@router.get("/tasks", response_model=TaskListResponse)
async def list_all_tasks(
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    sort: str = Query("created", pattern="^(created|difficulty)$"),
    difficulty_order: str = Query("asc", pattern="^(asc|desc)$"),
    topic_id: str | None = Query(None),
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.list_all_tasks(
        user, limit, offset, sort, difficulty_order, topic_id
    )


@router.get("/topics/{topic_id}/tasks", response_model=TaskListResponse)
async def list_tasks_for_topic(
    topic_id: str,
    filter: str = Query("all", pattern="^(all|todo|attempted)$"),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.list_tasks_for_topic(topic_id, filter, limit, offset, user)


@router.get("/tasks/{task_id}", response_model=TaskDetailResponse)
async def get_task(
    task_id: str,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.get_task_detail(task_id)


@router.post("/tasks/{task_id}/run", response_model=RunCodeResponse)
async def run_code(
    task_id: str,
    body: RunCodeRequest,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.run_code(task_id, body)


@router.post("/tasks/{task_id}/test", response_model=QuickTestResponse)
async def quick_test_code(
    task_id: str,
    body: QuickTestRequest,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.quick_test_code(task_id, body)


@router.post("/tasks/{task_id}/submit", response_model=SubmitCodeResponse)
async def submit_code(
    task_id: str,
    body: SubmitCodeRequest,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.submit_code(task_id, body, user)


@router.get("/tasks/{task_id}/solution", response_model=SolutionResponse)
async def get_solution(
    task_id: str,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.get_solution(task_id, user)


@router.post("/tasks/{task_id}/analyze", response_model=AnalyzeResponse)
async def analyze_code(
    task_id: str,
    body: AnalyzeRequest,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.analyze_code(task_id, body, user)


@router.post("/tasks/{task_id}/chat", response_model=ChatResponse)
async def chat_with_ai(
    task_id: str,
    body: ChatRequest,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.chat_with_ai(task_id, body, user)


@router.get("/tasks/{task_id}/chat/history", response_model=ChatHistoryResponse)
async def get_chat_history(
    task_id: str,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.get_chat_history(task_id, user)


@router.put("/tasks/{task_id}/save", response_model=SaveCodeResponse)
async def save_code(
    task_id: str,
    body: SaveCodeRequest,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.save_code(task_id, body, user)


@router.get("/tasks/{task_id}/saved-code", response_model=SavedCodeGetResponse)
async def get_saved_code(
    task_id: str,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.get_saved_code(task_id, user)


@router.post("/tasks/{task_id}/timer/start", response_model=TimerStartResponse)
async def timer_start(
    task_id: str,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.timer_start(task_id, user)


@router.post("/tasks/{task_id}/timer/reset-start", response_model=TimerStartResponse)
async def timer_reset_and_start(
    task_id: str,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.timer_reset_and_start(task_id, user)


@router.post("/tasks/{task_id}/timer/pause", response_model=TimerPauseResponse)
async def timer_pause(
    task_id: str,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.timer_pause(task_id, user)


@router.get("/tasks/{task_id}/timer", response_model=TimerResponse)
async def timer_get(
    task_id: str,
    user: User = Depends(get_current_user),
    service: TaskService = Depends(get_task_service),
):
    return await service.timer_get(task_id, user)
