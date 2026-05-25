import uuid
import asyncio
import logging
from datetime import date, datetime, timezone
from typing import Any, Literal

from celery.exceptions import TimeoutError as CeleryTimeoutError
from fastapi import HTTPException, status
from sqlalchemy import case, delete, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.cache import invalidate_user_cache, invalidate_user_scopes
from app.celery_app import celery_app
from app.config import get_settings
from app.models.chat import ChatMessage
from app.models.daily_task import DailyTaskItem
from app.models.saved_code import SavedCode
from app.models.solution import TaskSolution
from app.models.task import Task
from app.models.task_attempt import TaskAttempt
from app.models.timer import TaskTimer
from app.models.timer_session import TaskTimerSession
from app.models.user import User
from app.models.user_progress import UserTopicProgress
from app.models.user_xp_event import UserXpEvent
from app.services.sm2 import apply_sm2_to_topic_progress
from app.schemas.task import (
    AnalyzeRequest,
    AnalyzeResponse,
    ChatHistoryMessage,
    ChatHistoryResponse,
    ChatRequest,
    ChatResponse,
    QuickTestRequest,
    QuickTestResponse,
    QuickTestResult,
    RunCodeRequest,
    RunCodeResponse,
    RunResult,
    SaveCodeRequest,
    SaveCodeResponse,
    SavedCodeGetResponse,
    SolutionItem,
    SolutionResponse,
    SubmitCodeRequest,
    SubmitCodeResponse,
    SubmitResult,
    TaskDetail,
    TaskDetailResponse,
    TaskExample,
    TaskListItem,
    TaskListResponse,
    TimerPauseResponse,
    TimerResponse,
    TimerStartResponse,
)
from app.utils.constants import AI_COOLDOWN_SECONDS

logger = logging.getLogger(__name__)
settings = get_settings()

AnalyzeStatus = Literal["needs_fix", "improvable", "ideal"]


class TaskService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def _get_task_or_404(self, task_id: str, *, load_examples: bool = False) -> Task:
        stmt = select(Task)
        if load_examples:
            stmt = stmt.options(selectinload(Task.examples))
        stmt = stmt.where(Task.id == uuid.UUID(task_id))
        result = await self.db.execute(stmt)
        task = result.scalar_one_or_none()
        if task is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
        return task

    async def _get_task_status_map(self, user_id: uuid.UUID) -> dict[uuid.UUID, str]:
        result = await self.db.execute(
            select(
                TaskAttempt.task_id,
                func.bool_or(TaskAttempt.success).label("has_success"),
                func.max(
                    case(
                        (TaskAttempt.success.is_(False), TaskAttempt.created_at),
                        else_=None,
                    )
                ).label("last_failed_at"),
            )
            .where(TaskAttempt.user_id == user_id)
            .group_by(TaskAttempt.task_id)
        )
        status_map: dict[uuid.UUID, str] = {}
        latest_attempted_task_id: uuid.UUID | None = None
        latest_attempted_at = None
        for task_id, has_success, last_failed_at in result.all():
            if has_success:
                status_map[task_id] = "solved"
                continue
            status_map[task_id] = "todo"
            if last_failed_at is not None and (
                latest_attempted_at is None or last_failed_at > latest_attempted_at
            ):
                latest_attempted_task_id = task_id
                latest_attempted_at = last_failed_at

        if latest_attempted_task_id is not None:
            status_map[latest_attempted_task_id] = "attempted"
        return status_map

    async def _record_attempt(self, user_id: uuid.UUID, task_id: uuid.UUID, success: bool) -> None:
        self.db.add(
            TaskAttempt(
                user_id=user_id,
                task_id=task_id,
                success=success,
                created_at=datetime.now(timezone.utc),
            )
        )

    async def _touch_topic_progress(self, user_id: uuid.UUID, topic_id: uuid.UUID) -> None:
        result = await self.db.execute(
            select(UserTopicProgress).where(
                UserTopicProgress.user_id == user_id,
                UserTopicProgress.topic_id == topic_id,
            )
        )
        progress = result.scalar_one_or_none()
        if progress is None:
            progress = UserTopicProgress(
                user_id=user_id,
                topic_id=topic_id,
            )
            self.db.add(progress)

        apply_sm2_to_topic_progress(progress, quality=2)

    async def _timer_elapsed_seconds(self, user_id: uuid.UUID, task_id: uuid.UUID) -> int:
        done = await self.db.scalar(
            select(func.coalesce(func.sum(func.extract("epoch", TaskTimerSession.ended_at - TaskTimerSession.started_at)), 0))
            .where(
                TaskTimerSession.user_id == user_id,
                TaskTimerSession.task_id == task_id,
            )
        )
        total = int(done or 0)
        current_q = await self.db.execute(
            select(TaskTimer).where(
                TaskTimer.user_id == user_id,
                TaskTimer.task_id == task_id,
            )
        )
        timer = current_q.scalar_one_or_none()
        if timer and timer.last_started_at is not None:
            now = datetime.now(timezone.utc)
            last = timer.last_started_at if timer.last_started_at.tzinfo else timer.last_started_at.replace(tzinfo=timezone.utc)
            total += max(0, int((now - last).total_seconds()))
        return total

    async def _pause_timer_for_task(self, user_id: uuid.UUID, task_id: uuid.UUID) -> int:
        result = await self.db.execute(
            select(TaskTimer).where(
                TaskTimer.user_id == user_id,
                TaskTimer.task_id == task_id,
            )
        )
        timer = result.scalar_one_or_none()
        if timer is None:
            return 0

        if timer.last_started_at is not None:
            now = datetime.now(timezone.utc)
            last = timer.last_started_at
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            self.db.add(
                TaskTimerSession(
                    user_id=user_id,
                    task_id=task_id,
                    started_at=last,
                    ended_at=now,
                )
            )

        timer.last_started_at = None
        return await self._timer_elapsed_seconds(user_id, task_id)

    async def list_all_tasks(
        self,
        user: User,
        limit: int,
        offset: int,
        sort: str,
        difficulty_order: str,
        topic_id: str | None,
    ) -> TaskListResponse:
        stmt = select(Task).options(selectinload(Task.topic))
        if topic_id:
            stmt = stmt.where(Task.topic_id == uuid.UUID(topic_id))
        result = await self.db.execute(stmt)
        tasks = list(result.scalars().all())

        today = date.today()
        daily_rows = await self.db.execute(
            select(DailyTaskItem).where(DailyTaskItem.date == today)
        )
        daily_items = daily_rows.scalars().all()
        for daily in daily_items:
            await self.db.refresh(daily, ["task"])
            await self.db.refresh(daily.task, ["topic"])
            if all(t.id != daily.task.id for t in tasks):
                tasks.insert(0, daily.task)

        status_map = await self._get_task_status_map(user.id)

        items: list[TaskListItem] = []
        for t in tasks:
            t_status = status_map.get(t.id, "todo")
            items.append(
                TaskListItem(
                    id=str(t.id),
                    title=t.title,
                    status=t_status,
                    difficulty=t.difficulty,
                    topicId=str(t.topic_id),
                    topicTitle=t.topic.title if t.topic is not None else "",
                )
            )

        if sort == "difficulty":
            difficulty_rank = {"Easy": 0, "Medium": 1, "Hard": 2}
            reverse = difficulty_order == "desc"
            items.sort(
                key=lambda i: difficulty_rank.get(i.difficulty, 1),
                reverse=reverse,  # type: ignore[arg-type]
            )

        total = len(items)
        paginated = items[offset : offset + limit]
        return TaskListResponse(tasks=paginated, total=total)

    async def list_tasks_for_topic(
        self,
        topic_id: str,
        filter: str,
        limit: int,
        offset: int,
        user: User,
    ) -> TaskListResponse:
        result = await self.db.execute(
            select(Task)
            .options(selectinload(Task.topic))
            .where(Task.topic_id == uuid.UUID(topic_id))
        )
        tasks = result.scalars().all()
        status_map = await self._get_task_status_map(user.id)

        items = []
        for t in tasks:
            t_status = status_map.get(t.id, "todo")
            if filter != "all" and t_status != filter:
                continue
            items.append(
                TaskListItem(
                    id=str(t.id),
                    title=t.title,
                    status=t_status,
                    difficulty=t.difficulty,
                    topicId=str(t.topic_id),
                    topicTitle=t.topic.title if t.topic is not None else "",
                )
            )

        total = len(items)
        paginated = items[offset : offset + limit]
        return TaskListResponse(tasks=paginated, total=total)

    async def get_task_detail(self, task_id: str) -> TaskDetailResponse:
        task = await self._get_task_or_404(task_id, load_examples=True)

        result = await self.db.execute(
            select(Task).options(selectinload(Task.topic)).where(Task.id == task.id)
        )
        task_with_topic = result.scalar_one()

        visible = [e for e in (task.examples or []) if not e.hidden]
        examples = (
            [TaskExample(input=e.input, output=e.output) for e in visible] if visible else None
        )

        return TaskDetailResponse(
            task=TaskDetail(
                id=str(task.id),
                title=task.title,
                description=task.description,
                examples=examples,
                starterCode=task.starter_code,
                difficulty=task.difficulty,
                topicId=str(task_with_topic.topic_id),
                topicTitle=task_with_topic.topic.title,
            )
        )

    async def _run_celery_task(
        self,
        *,
        task_name: str,
        args: tuple,
        operation_name: str,
        timeout_seconds: int,
        queue_unavailable_detail: str,
        timeout_detail: str,
        worker_failed_detail: str,
    ) -> object:
        logger.info("Celery task enqueue: %s", operation_name)
        try:
            async_result = celery_app.send_task(task_name, args=args)
        except Exception as exc:
            logger.exception("Celery task enqueue failed: %s", operation_name)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=queue_unavailable_detail,
            ) from exc

        logger.info("Celery task started: %s (task_id=%s)", operation_name, async_result.id)
        try:
            result = await asyncio.to_thread(
                async_result.get,
                timeout=timeout_seconds,
            )
            logger.info("Celery task finished: %s (task_id=%s)", operation_name, async_result.id)
            return result
        except CeleryTimeoutError as exc:
            logger.error("Celery task timeout: %s (task_id=%s)", operation_name, async_result.id)
            raise HTTPException(
                status_code=status.HTTP_504_GATEWAY_TIMEOUT,
                detail=timeout_detail,
            ) from exc
        except Exception as exc:
            logger.exception("Celery task failed: %s (task_id=%s)", operation_name, async_result.id)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=worker_failed_detail,
            ) from exc

    async def _execute_code_via_worker(self, code: str) -> dict:
        return await self._run_celery_task(
            task_name="app.celery_tasks.run_code_task",
            args=(code,),
            operation_name="run_code",
            timeout_seconds=settings.CELERY_TASK_TIMEOUT_SECONDS,
            queue_unavailable_detail="Sandbox queue is temporarily unavailable. Please retry.",
            timeout_detail="Sandbox execution timed out in worker. Please retry.",
            worker_failed_detail="Sandbox worker is temporarily unavailable. Please retry.",
        )

    async def _run_tests_via_worker(
        self,
        user_code: str,
        examples: list[dict],
        starter_code: str | None,
    ) -> dict:
        return await self._run_celery_task(
            task_name="app.celery_tasks.run_tests_task",
            args=(user_code, examples, starter_code),
            operation_name="run_tests",
            timeout_seconds=settings.CELERY_TASK_TIMEOUT_SECONDS,
            queue_unavailable_detail="Sandbox queue is temporarily unavailable. Please retry.",
            timeout_detail="Sandbox execution timed out in worker. Please retry.",
            worker_failed_detail="Sandbox worker is temporarily unavailable. Please retry.",
        )

    async def _run_ai_analyze_via_worker(
        self,
        *,
        task_title: str,
        task_difficulty: str,
        task_description: str,
        code: str,
        is_task_solved: bool,
        question: str | None,
    ) -> dict[str, Any]:
        result = await self._run_celery_task(
            task_name="app.celery_tasks.generate_analysis_task",
            args=(task_title, task_difficulty, task_description, code, is_task_solved, question),
            operation_name="analyze_code",
            timeout_seconds=settings.CELERY_AI_TIMEOUT_SECONDS,
            queue_unavailable_detail="AI queue is temporarily unavailable. Please retry.",
            timeout_detail="AI response timed out in worker. Please retry.",
            worker_failed_detail="AI worker is temporarily unavailable. Please retry.",
        )
        if isinstance(result, dict):
            return result
        return {}

    @staticmethod
    def _format_analysis_message(
        *,
        status: AnalyzeStatus,
        explanation: str,
        fixed_code: str | None,
        improvements: list[str],
    ) -> str:
        intro_map = {
            "needs_fix": "В коде есть ошибки, которые стоит исправить.",
            "improvable": "Код работает, но его можно сделать лучше.",
            "ideal": "Решение выглядит очень сильным и аккуратным.",
        }
        blocks = [intro_map[status], explanation.strip()]
        if fixed_code:
            blocks.append(f"Вот исправленный вариант:\n{fixed_code}")
        if improvements:
            improvements_text = "\n".join(f"- {item}" for item in improvements)
            blocks.append(f"Если захотите улучшить решение еще сильнее:\n{improvements_text}")
        if status == "ideal":
            blocks.append("Существенных улучшений не требуется.")
        return "\n\n".join(blocks)

    async def _run_ai_chat_via_worker(
        self,
        *,
        task_title: str,
        task_difficulty: str,
        task_description: str,
        message: str,
        code: str,
        chat_history: list[dict[str, str]] | None,
    ) -> str:
        result = await self._run_celery_task(
            task_name="app.celery_tasks.generate_chat_response_task",
            args=(task_title, task_difficulty, task_description, message, code, chat_history),
            operation_name="chat_with_ai",
            timeout_seconds=settings.CELERY_AI_TIMEOUT_SECONDS,
            queue_unavailable_detail="AI queue is temporarily unavailable. Please retry.",
            timeout_detail="AI response timed out in worker. Please retry.",
            worker_failed_detail="AI worker is temporarily unavailable. Please retry.",
        )
        return str(result)

    async def run_code(self, task_id: str, body: RunCodeRequest) -> RunCodeResponse:
        await self._get_task_or_404(task_id)

        result = await self._execute_code_via_worker(body.code)

        return RunCodeResponse(
            result=RunResult(
                type=result["type"],
                message=result["output"] or result["error"] or "",
                output=result["output"],
                error=result["error"],
            )
        )

    async def quick_test_code(self, task_id: str, body: QuickTestRequest) -> QuickTestResponse:
        task = await self._get_task_or_404(task_id, load_examples=True)

        visible = [e for e in (task.examples or []) if not e.hidden]
        examples = [{"input": e.input, "output": e.output} for e in visible]

        test_result = await self._run_tests_via_worker(body.code, examples, task.starter_code)

        return QuickTestResponse(
            result=QuickTestResult(
                success=test_result["success"],
                message=test_result["message"],
                testsPassed=test_result["passed"],
                testsTotal=test_result["total"],
            )
        )

    async def submit_code(self, task_id: str, body: SubmitCodeRequest, user: User) -> SubmitCodeResponse:
        task = await self._get_task_or_404(task_id, load_examples=True)
        task_uuid = task.id

        examples = [{"input": e.input, "output": e.output} for e in (task.examples or [])]
        test_result = await self._run_tests_via_worker(body.code, examples, task.starter_code)

        if not test_result["success"] and test_result["total"] > 0:
            await self._record_attempt(user.id, task_uuid, False)
            await self._touch_topic_progress(user.id, task.topic_id)
            await self._pause_timer_for_task(user.id, task_uuid)
            await self.db.commit()
            await invalidate_user_scopes(user.id, ["reviews", "dashboard"])
            await invalidate_user_cache(user.id)
            return SubmitCodeResponse(
                result=SubmitResult(
                    success=False,
                    message=test_result["message"],
                    xpGained=0,
                    testsPassed=test_result["passed"],
                    testsTotal=test_result["total"],
                )
            )

        already_solved = bool(
            await self.db.scalar(
                select(func.count())
                .select_from(TaskAttempt)
                .where(
                    TaskAttempt.user_id == user.id,
                    TaskAttempt.task_id == task_uuid,
                    TaskAttempt.success.is_(True),
                )
            )
        )

        xp_gained = 0 if already_solved else 50

        if xp_gained > 0:
            self.db.add(
                UserXpEvent(
                    user_id=user.id,
                    delta=xp_gained,
                    reason="task_solved",
                    created_at=datetime.now(timezone.utc),
                )
            )

        progress_q = await self.db.execute(
            select(UserTopicProgress).where(
                UserTopicProgress.user_id == user.id,
                UserTopicProgress.topic_id == task.topic_id,
            )
        )
        progress = progress_q.scalar_one_or_none()
        if progress is None:
            progress = UserTopicProgress(
                user_id=user.id,
                topic_id=task.topic_id,
            )
            self.db.add(progress)
        apply_sm2_to_topic_progress(progress, quality=4)

        solved_in_topic = await self.db.execute(
            select(func.count())
            .select_from(TaskAttempt)
            .join(Task, Task.id == TaskAttempt.task_id)
            .where(
                TaskAttempt.user_id == user.id,
                TaskAttempt.success.is_(True),
                Task.topic_id == task.topic_id,
            )
        )
        _solved_count = solved_in_topic.scalar() or 0
        await self._record_attempt(user.id, task_uuid, True)

        await self.db.flush()
        await self._pause_timer_for_task(user.id, task_uuid)
        await self.db.commit()
        await invalidate_user_scopes(user.id, ["reviews", "dashboard"])
        await invalidate_user_cache(user.id)
        try:
            celery_app.send_task("app.celery_tasks.check_achievements_task", args=(str(user.id),))
        except Exception:
            # Achievements check is async side effect; submit must not fail here.
            logger.exception("Failed to enqueue achievements check for user_id=%s", user.id)

        msg = test_result["message"] if test_result["total"] > 0 else "Задача решена!"
        return SubmitCodeResponse(
            result=SubmitResult(
                success=True,
                message=msg,
                xpGained=xp_gained,
                testsPassed=test_result["passed"] if test_result["total"] > 0 else None,
                testsTotal=test_result["total"] if test_result["total"] > 0 else None,
            )
        )

    async def get_solution(self, task_id: str, user: User) -> SolutionResponse:
        task = await self._get_task_or_404(task_id)

        solved_exists = await self.db.scalar(
            select(func.count())
            .select_from(TaskAttempt)
            .where(
                TaskAttempt.user_id == user.id,
                TaskAttempt.task_id == task.id,
                TaskAttempt.success.is_(True),
            )
        )
        if not solved_exists:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Решите задачу, чтобы открыть примеры решений",
            )

        result = await self.db.execute(
            select(TaskSolution)
            .where(TaskSolution.task_id == task.id)
            .order_by(TaskSolution.id.asc())
            .limit(1)
        )
        solution = result.scalars().first()
        if solution is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="PEP8 solution not found",
            )

        return SolutionResponse(
            solution=SolutionItem(
                id=str(solution.id),
                code=solution.code,
                author=solution.author,
                description=solution.description,
            )
        )

    async def analyze_code(self, task_id: str, body: AnalyzeRequest, user: User) -> AnalyzeResponse:
        task = await self._get_task_or_404(task_id)
        solved_exists = await self.db.scalar(
            select(func.count())
            .select_from(TaskAttempt)
            .where(
                TaskAttempt.user_id == user.id,
                TaskAttempt.task_id == task.id,
                TaskAttempt.success.is_(True),
            )
        )

        now = datetime.now(timezone.utc)
        if user.last_ai_analysis_at is not None:
            last = user.last_ai_analysis_at
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            elapsed = (now - last).total_seconds()
            remaining = AI_COOLDOWN_SECONDS - elapsed
            if remaining > 0:
                return AnalyzeResponse(
                    analysis="",
                    status="improvable",
                    explanation="Подождите перед следующим анализом.",
                    fixedCode=None,
                    improvements=[],
                    cooldownRemaining=int(remaining),
                )

        user.last_ai_analysis_at = now

        user_msg = ChatMessage(
            user_id=user.id,
            task_id=uuid.UUID(task_id),
            role="user",
            text=body.question or "Проверь мой код на ошибки и предложи исправление.",
        )
        self.db.add(user_msg)

        analysis_payload = await self._run_ai_analyze_via_worker(
            task_title=task.title,
            task_difficulty=task.difficulty,
            task_description=task.description or "",
            code=body.code,
            is_task_solved=bool(solved_exists),
            question=body.question,
        )
        raw_status = analysis_payload.get("status")
        if raw_status == "needs_fix":
            status: AnalyzeStatus = "needs_fix"
        elif raw_status == "improvable":
            status = "improvable"
        else:
            status = "ideal"
        explanation = str(analysis_payload.get("explanation") or "Код выглядит корректно.").strip()
        raw_fixed_code = analysis_payload.get("fixed_code")
        fixed_code = raw_fixed_code.strip() if isinstance(raw_fixed_code, str) else None
        if fixed_code == "":
            fixed_code = None
        raw_improvements = analysis_payload.get("improvements")
        improvements = [
            str(item).strip()
            for item in (raw_improvements if isinstance(raw_improvements, list) else [])
            if str(item).strip()
        ][:5]

        if status == "needs_fix" and not fixed_code:
            status = "improvable" if improvements else "ideal"
        if status == "ideal":
            fixed_code = None
            improvements = []

        analysis_text = self._format_analysis_message(
            status=status,
            explanation=explanation,
            fixed_code=fixed_code,
            improvements=improvements,
        )

        ai_msg = ChatMessage(
            user_id=user.id,
            task_id=uuid.UUID(task_id),
            role="ai",
            text=analysis_text,
        )
        self.db.add(ai_msg)
        await self.db.commit()

        return AnalyzeResponse(
            analysis=analysis_text,
            status=status,
            explanation=explanation,
            fixedCode=fixed_code,
            improvements=improvements,
            cooldownRemaining=AI_COOLDOWN_SECONDS,
        )

    async def chat_with_ai(self, task_id: str, body: ChatRequest, user: User) -> ChatResponse:
        task = await self._get_task_or_404(task_id)
        history_rows = await self.db.execute(
            select(ChatMessage.role, ChatMessage.text)
            .where(
                ChatMessage.user_id == user.id,
                ChatMessage.task_id == uuid.UUID(task_id),
            )
            .order_by(desc(ChatMessage.created_at))
            .limit(10)
        )
        history_pairs = list(reversed(history_rows.all()))
        history = [{"role": role, "text": text} for role, text in history_pairs]

        user_msg = ChatMessage(
            user_id=user.id,
            task_id=uuid.UUID(task_id),
            role="user",
            text=body.message,
        )
        self.db.add(user_msg)
        await self.db.flush()

        ai_text = await self._run_ai_chat_via_worker(
            task_title=task.title,
            task_difficulty=task.difficulty,
            task_description=task.description or "",
            message=body.message,
            code=body.code,
            chat_history=history,
        )

        ai_msg = ChatMessage(
            user_id=user.id,
            task_id=uuid.UUID(task_id),
            role="ai",
            text=ai_text,
        )
        self.db.add(ai_msg)
        await self.db.commit()

        return ChatResponse(
            response=ai_text,
            messageId=str(ai_msg.id),
        )

    async def get_chat_history(self, task_id: str, user: User) -> ChatHistoryResponse:
        await self._get_task_or_404(task_id)

        result = await self.db.execute(
            select(ChatMessage)
            .where(
                ChatMessage.user_id == user.id,
                ChatMessage.task_id == uuid.UUID(task_id),
            )
            .order_by(ChatMessage.created_at)
        )
        msgs = result.scalars().all()

        return ChatHistoryResponse(
            messages=[
                ChatHistoryMessage(
                    id=str(m.id),
                    role=m.role,
                    text=m.text,
                    timestamp=m.created_at.isoformat(),
                )
                for m in msgs
            ]
        )

    async def save_code(self, task_id: str, body: SaveCodeRequest, user: User) -> SaveCodeResponse:
        await self._get_task_or_404(task_id)
        task_uuid = uuid.UUID(task_id)

        result = await self.db.execute(
            select(SavedCode).where(
                SavedCode.user_id == user.id,
                SavedCode.task_id == task_uuid,
            )
        )
        saved = result.scalar_one_or_none()

        now = datetime.now(timezone.utc)
        if saved is None:
            saved = SavedCode(
                user_id=user.id,
                task_id=task_uuid,
                code=body.code,
                updated_at=now,
            )
            self.db.add(saved)
        else:
            saved.code = body.code
            saved.updated_at = now

        await self.db.commit()
        await invalidate_user_cache(user.id)

        return SaveCodeResponse(saved=True, timestamp=now.isoformat())

    async def get_saved_code(self, task_id: str, user: User) -> SavedCodeGetResponse:
        await self._get_task_or_404(task_id)

        result = await self.db.execute(
            select(SavedCode).where(
                SavedCode.user_id == user.id,
                SavedCode.task_id == uuid.UUID(task_id),
            )
        )
        saved = result.scalar_one_or_none()
        if saved is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No saved code found",
            )

        return SavedCodeGetResponse(
            code=saved.code,
            timestamp=saved.updated_at.isoformat(),
        )

    async def timer_start(self, task_id: str, user: User) -> TimerStartResponse:
        await self._get_task_or_404(task_id)
        task_uuid = uuid.UUID(task_id)
        now = datetime.now(timezone.utc)

        result = await self.db.execute(
            select(TaskTimer).where(
                TaskTimer.user_id == user.id,
                TaskTimer.task_id == task_uuid,
            )
        )
        timer = result.scalar_one_or_none()

        if timer is None:
            timer = TaskTimer(
                user_id=user.id,
                task_id=task_uuid,
                last_started_at=now,
            )
            self.db.add(timer)
        elif timer.last_started_at is None:
            timer.last_started_at = now

        await self.db.commit()
        await invalidate_user_cache(user.id)

        return TimerStartResponse(
            started=True,
            startTime=now.isoformat(),
            elapsedSeconds=await self._timer_elapsed_seconds(user.id, task_uuid),
        )

    async def timer_reset_and_start(self, task_id: str, user: User) -> TimerStartResponse:
        """Сброс накопленного времени и автостарт (при каждом открытии страницы задачи)."""
        await self._get_task_or_404(task_id)
        task_uuid = uuid.UUID(task_id)
        now = datetime.now(timezone.utc)

        result = await self.db.execute(
            select(TaskTimer).where(
                TaskTimer.user_id == user.id,
                TaskTimer.task_id == task_uuid,
            )
        )
        timer = result.scalar_one_or_none()

        if timer is None:
            timer = TaskTimer(
                user_id=user.id,
                task_id=task_uuid,
                last_started_at=now,
            )
            self.db.add(timer)
        else:
            await self.db.execute(
                delete(TaskTimerSession).where(
                    TaskTimerSession.user_id == user.id,
                    TaskTimerSession.task_id == task_uuid,
                )
            )
            timer.last_started_at = now

        await self.db.commit()
        await invalidate_user_cache(user.id)

        return TimerStartResponse(
            started=True,
            startTime=now.isoformat(),
            elapsedSeconds=0,
        )

    async def timer_pause(self, task_id: str, user: User) -> TimerPauseResponse:
        await self._get_task_or_404(task_id)
        elapsed_seconds = await self._pause_timer_for_task(user.id, uuid.UUID(task_id))
        await self.db.commit()
        await invalidate_user_cache(user.id)

        return TimerPauseResponse(paused=True, elapsedSeconds=elapsed_seconds)

    async def timer_get(self, task_id: str, user: User) -> TimerResponse:
        await self._get_task_or_404(task_id)

        result = await self.db.execute(
            select(TaskTimer).where(
                TaskTimer.user_id == user.id,
                TaskTimer.task_id == uuid.UUID(task_id),
            )
        )
        timer = result.scalar_one_or_none()
        if timer is None:
            return TimerResponse(elapsedSeconds=0, isRunning=False)

        return TimerResponse(
            elapsedSeconds=await self._timer_elapsed_seconds(user.id, uuid.UUID(task_id)),
            isRunning=timer.last_started_at is not None,
        )
