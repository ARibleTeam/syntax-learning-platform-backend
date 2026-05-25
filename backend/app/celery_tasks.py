import asyncio
import uuid
from datetime import date

from sqlalchemy import select

from app.celery_app import celery_app
from app.database import async_session
from app.models.user import User
from app.services.gigachat_client import generate_chat_response, generate_code_analysis
from app.services.daily_task_generation import ensure_daily_task_exists
from app.utils.achievements import check_achievements
from app.utils.sandbox import execute_code, run_tests


@celery_app.task(name="app.celery_tasks.run_code_task")
def run_code_task(code: str) -> dict:
    return execute_code(code)


@celery_app.task(name="app.celery_tasks.run_tests_task")
def run_tests_task(user_code: str, examples: list[dict], starter_code: str | None) -> dict:
    return run_tests(user_code, examples, starter_code)


@celery_app.task(name="app.celery_tasks.generate_analysis_task")
def generate_analysis_task(
    task_title: str,
    task_difficulty: str,
    task_description: str,
    user_code: str,
    is_task_solved: bool,
    question: str | None,
) -> dict:
    return generate_code_analysis(
        task_title=task_title,
        task_difficulty=task_difficulty,
        task_description=task_description,
        user_code=user_code,
        is_task_solved=is_task_solved,
        question=question,
    )


@celery_app.task(name="app.celery_tasks.generate_chat_response_task")
def generate_chat_response_task(
    task_title: str,
    task_difficulty: str,
    task_description: str,
    user_message: str,
    user_code: str,
    chat_history: list[dict[str, str]] | None,
) -> str:
    return generate_chat_response(
        task_title=task_title,
        task_difficulty=task_difficulty,
        task_description=task_description,
        user_message=user_message,
        user_code=user_code,
        chat_history=chat_history,
    )


async def _check_achievements_async(user_id: str) -> dict:
    async with async_session() as session:
        user = await session.scalar(select(User).where(User.id == uuid.UUID(user_id)))
        if user is None:
            return {"ok": False, "reason": "user_not_found", "unlocked": []}

        unlocked = await check_achievements(user, session)
        await session.commit()
        return {"ok": True, "unlocked": unlocked}


@celery_app.task(name="app.celery_tasks.check_achievements_task")
def check_achievements_task(user_id: str) -> dict:
    return asyncio.run(_check_achievements_async(user_id))


async def _generate_daily_task_for_today_async() -> dict:
    async with async_session() as session:
        result = await ensure_daily_task_exists(session, day=date.today())
        return {
            "date": result.date.isoformat(),
            "lock_key": result.lock_key,
            "status": result.status,
        }


@celery_app.task(name="app.celery_tasks.generate_daily_task_for_today")
def generate_daily_task_for_today() -> dict:
    return asyncio.run(_generate_daily_task_for_today_async())
