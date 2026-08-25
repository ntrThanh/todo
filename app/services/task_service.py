import logging
from datetime import date, datetime

from sqlalchemy import desc
from sqlalchemy.orm import Session

from app.models import (
    Category,
    RepeatType,
    Task,
    TaskInstance,
    TaskStatus,
    TaskType,
)
from app.schemas.task import TaskCreate, TaskUpdate

logger = logging.getLogger("task_service")


class TaskService:
    """
    Business service layer managing Task and TaskInstance lifecycle.
    Keeps routers clean and focused on HTTP transport.
    """

    def __init__(self, db: Session, user_id: int | None = None):
        self.db = db
        self.user_id = user_id

    def create_task(self, data: TaskCreate, current_date: date | None = None) -> Task:
        """
        Create a new Task and generate its initial TaskInstance.
        """
        today = current_date or date.today()

        # Validate category if provided
        if data.category_id is not None:
            cat = self.db.query(Category).filter_by(id=data.category_id).first()
            if not cat:
                raise ValueError(f"Category ID {data.category_id} không tồn tại.")

        # Create Task parent record
        task = Task(
            user_id=self.user_id,
            title=data.title,
            description=data.description,
            priority=data.priority,
            category_id=data.category_id,
            task_type=data.task_type,
            repeat_type=data.repeat_type,
            active=True,
        )
        self.db.add(task)
        self.db.flush()  # Generate task.id

        # Generate appropriate TaskInstance
        if data.task_type == TaskType.ONE_TIME:
            target_date = data.scheduled_date or today
            overdue_days = max(0, (today - target_date).days)
            instance = TaskInstance(
                task_id=task.id,
                scheduled_date=target_date,
                status=TaskStatus.PENDING,
                carried_from_date=None,
                overdue_days=overdue_days,
            )
            self.db.add(instance)
            logger.info(
                f"Created One-time Task #{task.id} with instance on {target_date.isoformat()}"
            )

        elif data.task_type == TaskType.RECURRING:
            should_create_today = False
            if data.repeat_type == RepeatType.DAILY:
                should_create_today = True
            elif data.repeat_type == RepeatType.WEEKLY:
                if (
                    today.weekday() == task.created_at.weekday()
                    if task.created_at
                    else today.weekday()
                ):
                    should_create_today = True

            if should_create_today:
                instance = TaskInstance(
                    task_id=task.id,
                    scheduled_date=today,
                    status=TaskStatus.PENDING,
                    carried_from_date=None,
                    overdue_days=0,
                )
                self.db.add(instance)
                logger.info(
                    f"Created Recurring Task #{task.id} with today's instance on {today.isoformat()}"
                )

        self.db.commit()
        self.db.refresh(task)
        return task

    def get_task_by_id(self, task_id: int) -> Task | None:
        """
        Get Task entity by ID.
        """
        return self.db.query(Task).filter_by(id=task_id).first()

    def get_task_instance(
        self,
        task_id: int,
        target_date: date | None = None,
    ) -> TaskInstance | None:
        """
        Find a TaskInstance by task_id and target_date (or today / most recent instance).
        """
        if target_date is not None:
            return (
                self.db.query(TaskInstance)
                .filter_by(
                    task_id=task_id,
                    scheduled_date=target_date,
                )
                .first()
            )

        today = date.today()
        # Try today's instance first
        inst = (
            self.db.query(TaskInstance)
            .filter_by(
                task_id=task_id,
                scheduled_date=today,
            )
            .first()
        )

        if not inst:
            # Fallback to the latest instance ordered by scheduled_date desc
            inst = (
                self.db.query(TaskInstance)
                .filter_by(task_id=task_id)
                .order_by(desc(TaskInstance.scheduled_date))
                .first()
            )
        return inst

    def complete_task(
        self,
        task_id: int,
        target_date: date | None = None,
    ) -> TaskInstance:
        """
        Mark task instance as COMPLETED.
        """
        task = self.get_task_by_id(task_id)
        if not task:
            raise ValueError(f"Task #{task_id} không tồn tại.")

        today = target_date or date.today()
        instance = self.get_task_instance(task_id=task_id, target_date=today)

        if not instance:
            # If no instance exists for today (e.g. created on the fly), create it
            instance = TaskInstance(
                task_id=task_id,
                scheduled_date=today,
                status=TaskStatus.COMPLETED,
                completed_at=datetime.now(),
                overdue_days=0,
            )
            self.db.add(instance)
        else:
            instance.status = TaskStatus.COMPLETED
            instance.completed_at = datetime.now()

        self.db.commit()
        self.db.refresh(instance)
        logger.info(f"Task #{task_id} completed on {instance.scheduled_date}")
        return instance

    def uncomplete_task(
        self,
        task_id: int,
        target_date: date | None = None,
    ) -> TaskInstance:
        """
        Revert task instance to PENDING and recalculate overdue days.
        """
        task = self.get_task_by_id(task_id)
        if not task:
            raise ValueError(f"Task #{task_id} không tồn tại.")

        today = target_date or date.today()
        instance = self.get_task_instance(task_id=task_id, target_date=today)
        if not instance:
            raise ValueError(f"Không tìm thấy bản ghi TaskInstance cho Task #{task_id}.")

        instance.status = TaskStatus.PENDING
        instance.completed_at = None

        # Recalculate overdue days
        original_date = instance.carried_from_date or instance.scheduled_date
        instance.overdue_days = max(0, (today - original_date).days)

        self.db.commit()
        self.db.refresh(instance)
        logger.info(
            f"Task #{task_id} uncompleted (reverted to PENDING), overdue={instance.overdue_days}"
        )
        return instance

    def skip_task(
        self,
        task_id: int,
        target_date: date | None = None,
    ) -> TaskInstance:
        """
        Mark task instance as SKIPPED.
        """
        task = self.get_task_by_id(task_id)
        if not task:
            raise ValueError(f"Task #{task_id} không tồn tại.")

        today = target_date or date.today()
        instance = self.get_task_instance(task_id=task_id, target_date=today)
        if not instance:
            instance = TaskInstance(
                task_id=task_id,
                scheduled_date=today,
                status=TaskStatus.SKIPPED,
                completed_at=None,
                overdue_days=0,
            )
            self.db.add(instance)
        else:
            instance.status = TaskStatus.SKIPPED
            instance.completed_at = None

        self.db.commit()
        self.db.refresh(instance)
        logger.info(f"Task #{task_id} skipped on {instance.scheduled_date}")
        return instance

    def update_task(self, task_id: int, data: TaskUpdate) -> Task:
        """
        Update Task fields and adjust pending instance if scheduled_date changes.
        """
        task = self.get_task_by_id(task_id)
        if not task:
            raise ValueError(f"Task #{task_id} không tồn tại.")

        if data.category_id is not None:
            cat = self.db.query(Category).filter_by(id=data.category_id).first()
            if not cat:
                raise ValueError(f"Category ID {data.category_id} không tồn tại.")
            task.category_id = data.category_id

        if data.title is not None:
            task.title = data.title
        if data.description is not None:
            task.description = data.description
        if data.priority is not None:
            task.priority = data.priority
        if data.repeat_type is not None:
            task.repeat_type = data.repeat_type
        if data.active is not None:
            task.active = data.active

        # If scheduled_date changes for a ONE_TIME task
        if data.scheduled_date is not None and task.task_type == TaskType.ONE_TIME:
            pending_instance = (
                self.db.query(TaskInstance)
                .filter_by(task_id=task.id, status=TaskStatus.PENDING)
                .order_by(desc(TaskInstance.scheduled_date))
                .first()
            )
            if pending_instance:
                pending_instance.scheduled_date = data.scheduled_date
                today = date.today()
                pending_instance.overdue_days = max(0, (today - data.scheduled_date).days)
                pending_instance.carried_from_date = None

        self.db.commit()
        self.db.refresh(task)
        logger.info(f"Task #{task.id} updated successfully.")
        return task

    def delete_task(self, task_id: int) -> bool:
        """
        Delete a Task and its cascade instances.
        """
        task = self.get_task_by_id(task_id)
        if not task:
            raise ValueError(f"Task #{task_id} không tồn tại.")

        self.db.delete(task)
        self.db.commit()
        logger.info(f"Task #{task_id} deleted successfully.")
        return True
