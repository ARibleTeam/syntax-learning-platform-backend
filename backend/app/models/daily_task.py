import uuid
from datetime import date

from sqlalchemy import Date, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class DailyTaskItem(Base):
    """Набор общих задач на день для всех пользователей."""
    __tablename__ = "daily_task_items"
    __table_args__ = (UniqueConstraint("date", "task_id", name="uq_daily_task_items_date_task"),)

    date: Mapped[date] = mapped_column(Date, primary_key=True)
    task_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), primary_key=True
    )

    task: Mapped["Task"] = relationship()  # noqa: F821
