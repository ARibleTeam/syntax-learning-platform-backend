import uuid

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Topic(Base):
    __tablename__ = "topics"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    subtitle: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    color: Mapped[str] = mapped_column(String(20), default="#E0F2FE")
    difficulty: Mapped[str] = mapped_column(String(20), default="Easy")
    code_snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Расширенное описание темы
    long_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    theory_sections: Mapped[list["TheorySection"]] = relationship(
        back_populates="topic", cascade="all, delete-orphan", order_by="TheorySection.sort_order"
    )
    tasks: Mapped[list["Task"]] = relationship(back_populates="topic", cascade="all, delete-orphan")  # noqa: F821

    __table_args__ = (
        CheckConstraint("difficulty IN ('Easy', 'Medium', 'Hard')", name="ck_topic_difficulty"),
        UniqueConstraint("title", name="uq_topic_title"),
    )


class TheorySection(Base):
    __tablename__ = "theory_sections"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    topic_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("topics.id", ondelete="CASCADE"), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    topic: Mapped["Topic"] = relationship(back_populates="theory_sections")

    __table_args__ = (
        UniqueConstraint("topic_id", "sort_order", name="uq_theory_section_topic_sort"),
    )
