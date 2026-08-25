from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Date, DateTime, ForeignKey, Index, Integer, UniqueConstraint, func
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.enums import TaskStatus

if TYPE_CHECKING:
    from app.models.task import Task


class TaskInstance(Base):
    __tablename__ = "task_instances"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    task_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("tasks.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    scheduled_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    status: Mapped[TaskStatus] = mapped_column(
        SQLEnum(TaskStatus, native_enum=False, length=20),
        default=TaskStatus.PENDING,
        nullable=False,
        index=True,
    )

    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    carried_from_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    overdue_days: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Relationship to parent Task
    task: Mapped["Task"] = relationship("Task", back_populates="instances")

    # Table constraints & multi-column indexes
    __table_args__ = (
        UniqueConstraint("task_id", "scheduled_date", name="uq_task_scheduled_date"),
        Index("ix_task_instances_date_status", "scheduled_date", "status"),
    )

    def __repr__(self) -> str:
        return (
            f"<TaskInstance id={self.id} task_id={self.task_id} "
            f"date={self.scheduled_date} status={self.status.value}>"
        )
