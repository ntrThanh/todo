from datetime import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import Priority, RepeatType, TaskType

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.task_instance import TaskInstance
    from app.models.user import User


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    priority: Mapped[Priority] = mapped_column(
        SQLEnum(Priority, native_enum=False, length=20),
        default=Priority.MEDIUM,
        nullable=False,
        index=True,
    )

    category_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("categories.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    task_type: Mapped[TaskType] = mapped_column(
        SQLEnum(TaskType, native_enum=False, length=20),
        default=TaskType.ONE_TIME,
        nullable=False,
        index=True,
    )

    repeat_type: Mapped[RepeatType] = mapped_column(
        SQLEnum(RepeatType, native_enum=False, length=20),
        default=RepeatType.NONE,
        nullable=False,
    )

    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )

    # Relationships
    user: Mapped[Optional["User"]] = relationship("User", back_populates="tasks")
    category: Mapped[Optional["Category"]] = relationship("Category", back_populates="tasks")
    instances: Mapped[list["TaskInstance"]] = relationship(
        "TaskInstance",
        back_populates="task",
        cascade="all, delete-orphan",
        lazy="selectin",
    )

    def __repr__(self) -> str:
        return f"<Task id={self.id} title='{self.title}' type={self.task_type.value}>"
