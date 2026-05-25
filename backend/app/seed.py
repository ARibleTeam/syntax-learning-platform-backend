import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import select

from app.database import async_session
from app.models.achievement import Achievement, UserAchievement
from app.models.chat import ChatMessage
from app.models.notification import Notification
from app.models.solution import TaskSolution
from app.models.task import Task, TaskExample
from app.models.task_attempt import TaskAttempt
from app.models.topic import TheorySection, Topic
from app.models.user import User
from app.models.user_progress import UserTopicProgress
from app.models.user_xp_event import UserXpEvent
from app.utils.security import hash_password

logger = logging.getLogger("pymastery.seed")

SEED_DATA_DIR = Path(__file__).resolve().parent.parent / "seed_data"
THEORY_JSON_PATH = SEED_DATA_DIR / "theory.json"
TASKS_JSON_PATH = SEED_DATA_DIR / "tasks.json"

ACHIEVEMENTS_DATA = [
    {"title": "В огне", "description": "Поддерживай стрик 7 дней", "icon_url": "/static/achievements/fire.svg", "condition_key": "streak_days", "condition_value": 7, "unlocked": True},
    {"title": "Мастер кода", "description": "Реши 50 задач", "icon_url": "/static/achievements/medal.svg", "condition_key": "total_solved", "condition_value": 50, "unlocked": False},
    {"title": "Багхантер", "description": "Исправь 20 ошибок", "icon_url": "/static/achievements/bug.svg", "condition_key": "total_errors", "condition_value": 20, "unlocked": False},
    {"title": "Снайпер", "description": "100% точность в теме", "icon_url": "/static/achievements/target.svg", "condition_key": "topic_accuracy_pct", "condition_value": 100, "unlocked": False},
    {"title": "Первый модуль", "description": "Заверши любую тему целиком", "icon_url": "/static/achievements/zap.svg", "condition_key": "first_completed_topic", "condition_value": 1, "unlocked": False},
    {"title": "Алгоритм", "description": "Изучи все темы уровня Hard", "icon_url": "/static/achievements/code.svg", "condition_key": "hard_topics_all", "condition_value": 1, "unlocked": False},
]


def _load_json(path: Path, root_key: str) -> list[dict[str, Any]]:
    if not path.exists():
        logger.warning("Seed file missing: %s", path)
        return []
    with path.open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        logger.warning("Seed JSON must be object: %s", path)
        return []
    value = data.get(root_key, [])
    if not isinstance(value, list):
        logger.warning("Seed JSON root key '%s' must be list in %s", root_key, path)
        return []
    return [item for item in value if isinstance(item, dict)]


def _safe_int(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _normalize_difficulty(value: Any) -> str:
    if value in {"Easy", "Medium", "Hard"}:
        return str(value)
    return "Easy"


async def seed_data() -> None:
    async with async_session() as session:
        existing = await session.execute(select(User).limit(1))
        if existing.scalar_one_or_none() is not None:
            logger.info("Database already seeded, skipping.")
            return

        logger.info("Seeding database from JSON files in %s", SEED_DATA_DIR)

        theory_items = _load_json(THEORY_JSON_PATH, "topics")
        task_items = _load_json(TASKS_JSON_PATH, "tasks")
        if not theory_items:
            logger.warning("No theory topics loaded from %s", THEORY_JSON_PATH)
        if not task_items:
            logger.warning("No tasks loaded from %s", TASKS_JSON_PATH)

        demo_user = User(
            name="Demo Student",
            email="demo@example.com",
            password_hash=hash_password("password123"),
        )
        session.add(demo_user)
        await session.flush()

        topic_map: dict[str, Topic] = {}
        topic_progress_map: dict[str, UserTopicProgress] = {}
        now = datetime.now(timezone.utc)

        for topic_index, item in enumerate(theory_items):
            title = str(item.get("title", "")).strip()
            if not title:
                continue

            topic = Topic(
                title=title,
                subtitle=str(item.get("subtitle") or title).strip(),
                color=str(item.get("color") or "#E0F2FE"),
                difficulty=_normalize_difficulty(item.get("difficulty")),
                code_snippet=item.get("codeSnippet"),
                long_description=item.get("longDescription"),
                sort_order=_safe_int(item.get("sortOrder"), topic_index),
            )
            session.add(topic)
            await session.flush()

            for section_index, section in enumerate(item.get("sections", []) or []):
                section_title = str(section.get("title", "")).strip()
                section_content = str(section.get("content", "")).strip()
                if not section_title or not section_content:
                    continue
                session.add(
                    TheorySection(
                        topic_id=topic.id,
                        title=section_title,
                        content=section_content,
                        sort_order=_safe_int(section.get("sortOrder"), section_index),
                    )
                )

            progress = UserTopicProgress(
                user_id=demo_user.id,
                topic_id=topic.id,
                repetition=1,
                interval_days=1,
                ease_factor=2.5,
                last_reviewed_at=now - timedelta(days=min(topic_index, 6)),
            )
            session.add(progress)
            topic_map[title] = topic
            topic_progress_map[title] = progress

        await session.flush()

        created_tasks: list[Task] = []
        for task_index, item in enumerate(task_items):
            topic_title = str(item.get("topicTitle") or "").strip()
            topic = topic_map.get(topic_title)
            if topic is None:
                logger.warning(
                    "Skipping task '%s': topic '%s' not found in theory.json",
                    item.get("title"),
                    topic_title,
                )
                continue

            task = Task(
                topic_id=topic.id,
                title=str(item.get("title", "")).strip() or f"Imported task #{task_index + 1}",
                difficulty=_normalize_difficulty(item.get("difficulty")),
                description=item.get("description"),
                starter_code=item.get("starterCode"),
            )
            session.add(task)
            await session.flush()

            examples = item.get("examples", []) or []
            for example_index, example in enumerate(examples):
                session.add(
                    TaskExample(
                        task_id=task.id,
                        input=str(example.get("input", "")),
                        output=str(example.get("output", "")),
                        hidden=bool(example.get("hidden", False)),
                        sort_order=_safe_int(example.get("sortOrder"), example_index),
                    )
                )

            solution = item.get("solution") or {}
            solution_code = str(solution.get("code") or item.get("starterCode") or "def solve(*args, **kwargs):\n    pass")
            session.add(
                TaskSolution(
                    task_id=task.id,
                    code=solution_code,
                    author=str(solution.get("author") or "Система"),
                    description=solution.get("description"),
                )
            )

            session.add(
                ChatMessage(
                    user_id=demo_user.id,
                    task_id=task.id,
                    role="ai",
                    text="Привет! Я AI-наставник. Решай задачу и, если понадобится, запрашивай анализ.",
                )
            )
            created_tasks.append(task)

        success_count = 0
        if created_tasks:
            for day_offset in range(6, -1, -1):
                day = now - timedelta(days=day_offset)
                attempts_today = 2 if day_offset % 2 == 0 else 1
                for shift in range(attempts_today):
                    task = created_tasks[(day_offset + shift) % len(created_tasks)]
                    success = shift == 0 or day_offset % 3 != 0
                    attempt_time = day.replace(hour=10 + shift * 2, minute=15, second=0, microsecond=0)
                    session.add(
                        TaskAttempt(
                            user_id=demo_user.id,
                            task_id=task.id,
                            success=success,
                            created_at=attempt_time,
                        )
                    )
                    if success:
                        success_count += 1

        xp_delta = max(600, success_count * 120)
        session.add(
            UserXpEvent(
                user_id=demo_user.id,
                delta=xp_delta,
                reason="seed_initial",
                created_at=now,
            )
        )

        for achievement_data in ACHIEVEMENTS_DATA:
            achievement = Achievement(
                title=achievement_data["title"],
                description=achievement_data["description"],
                icon_url=achievement_data["icon_url"],
                condition_key=achievement_data.get("condition_key"),
                condition_value=achievement_data.get("condition_value", 0),
            )
            session.add(achievement)
            await session.flush()
            if achievement_data["unlocked"]:
                session.add(UserAchievement(user_id=demo_user.id, achievement_id=achievement.id))

        session.add(
            Notification(
                user_id=demo_user.id,
                title="Seed completed",
                message="Тестовые данные загружены из JSON, активность создана за последние 7 дней.",
                type="system",
                read=False,
            )
        )

        await session.commit()
        logger.info(
            "Database seeded successfully (topics=%s, tasks=%s, weekly_attempts=%s).",
            len(topic_map),
            len(created_tasks),
            11 if created_tasks else 0,
        )
