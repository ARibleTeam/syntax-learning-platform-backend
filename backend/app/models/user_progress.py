import uuid

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class UserTopicProgress(Base):
    __tablename__ = "user_topic_progress"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    topic_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("topics.id", ondelete="CASCADE"), nullable=False)
    repetition: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    interval_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ease_factor: Mapped[float] = mapped_column(Float, default=2.5, nullable=False)
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["User"] = relationship(back_populates="topic_progress")  # noqa: F821
    topic: Mapped["Topic"] = relationship()  # noqa: F821

    __table_args__ = (
        UniqueConstraint("user_id", "topic_id", name="uq_user_topic"),
        CheckConstraint("repetition >= 0", name="ck_topic_progress_repetition_non_negative"),
        CheckConstraint("interval_days >= 0", name="ck_topic_progress_interval_non_negative"),
        CheckConstraint("ease_factor >= 1.3", name="ck_topic_progress_ease_factor_min"),
    )
