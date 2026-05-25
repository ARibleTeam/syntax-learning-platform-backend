from celery import Celery
from celery.schedules import crontab

from app.config import get_settings

settings = get_settings()

broker_url = settings.CELERY_BROKER_URL or settings.REDIS_URL
result_backend = settings.CELERY_RESULT_BACKEND or settings.REDIS_URL

celery_app = Celery(
    "pymastery",
    broker=broker_url,
    backend=result_backend,
    include=["app.celery_tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone=settings.CELERY_TIMEZONE,
    enable_utc=False,
    beat_schedule={
        "generate-daily-task-midnight": {
            "task": "app.celery_tasks.generate_daily_task_for_today",
            "schedule": crontab(hour=0, minute=0),
        }
    },
)
