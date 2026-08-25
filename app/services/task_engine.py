import logging
from datetime import date, timedelta

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import (
    AppState,
    RepeatType,
    Task,
    TaskInstance,
    TaskStatus,
    TaskType,
)

logger = logging.getLogger("task_engine")


class TaskEngine:
    """
    Core Task Engine responsible for:
    - Detecting day transitions.
    - Generating daily and weekly recurring task instances.
    - Carrying forward uncompleted one-time tasks to the next day with calculated overdue days.
    - Sequential processing of missed days when the app was closed for multiple days.
    - Maintaining idempotency and transaction integrity.
    """

    STATE_KEY_LAST_PROCESSED = "last_processed_date"

    def __init__(self, db: Session):
        self.db = db

    def get_last_processed_date(self) -> date | None:
        """
        Retrieve the last processed date from AppState.
        """
        state = self.db.query(AppState).filter_by(key=self.STATE_KEY_LAST_PROCESSED).first()
        if state and state.value:
            try:
                return date.fromisoformat(state.value.strip())
            except ValueError:
                logger.warning(f"Malformed date string in AppState: {state.value}")
                return None
        return None

    def update_last_processed_date(self, target_date: date) -> None:
        """
        Update the last processed date in AppState.
        """
        state = self.db.query(AppState).filter_by(key=self.STATE_KEY_LAST_PROCESSED).first()
        if not state:
            state = AppState(key=self.STATE_KEY_LAST_PROCESSED, value=target_date.isoformat())
            self.db.add(state)
        else:
            state.value = target_date.isoformat()
        self.db.flush()
        logger.info(f"Updated '{self.STATE_KEY_LAST_PROCESSED}' to {target_date.isoformat()}")

    def detect_new_day(self, current_date: date) -> bool:
        """
        Check if current_date is ahead of the last processed date.
        """
        last_date = self.get_last_processed_date()
        if last_date is None:
            return True
        return current_date > last_date

    def calculate_overdue_days(self, original_date: date, current_date: date) -> int:
        """
        Calculate the number of overdue days from original scheduled date.
        """
        delta = (current_date - original_date).days
        return max(0, delta)

    def generate_daily_recurring_tasks(self, target_date: date) -> int:
        """
        Generate TaskInstance for all active daily recurring tasks for target_date.
        """
        return self.generate_recurring_instances(target_date, repeat_type_filter=RepeatType.DAILY)

    def generate_recurring_instances(
        self,
        target_date: date,
        repeat_type_filter: RepeatType | None = None,
    ) -> int:
        """
        Generate instances for active recurring tasks on target_date if they don't already exist.
        Supports Daily and Weekly recurring types.
        """
        query = self.db.query(Task).filter(
            Task.active == True,
            Task.task_type == TaskType.RECURRING,
        )

        if repeat_type_filter:
            query = query.filter(Task.repeat_type == repeat_type_filter)

        recurring_tasks: list[Task] = query.all()
        created_count = 0

        for task in recurring_tasks:
            # Check if this task matches the target_date
            should_schedule = False
            if task.repeat_type == RepeatType.DAILY:
                should_schedule = True
            elif task.repeat_type == RepeatType.WEEKLY:
                # Schedule on the same day of week as task creation date (or default Monday if unknown)
                task_weekday = task.created_at.weekday() if task.created_at else 0
                if target_date.weekday() == task_weekday:
                    should_schedule = True

            if not should_schedule:
                continue

            # Check if instance already exists (Idempotency)
            existing_instance = (
                self.db.query(TaskInstance)
                .filter_by(
                    task_id=task.id,
                    scheduled_date=target_date,
                )
                .first()
            )

            if not existing_instance:
                instance = TaskInstance(
                    task_id=task.id,
                    scheduled_date=target_date,
                    status=TaskStatus.PENDING,
                    carried_from_date=None,
                    overdue_days=0,
                )
                self.db.add(instance)
                created_count += 1
                logger.debug(
                    f"Generated recurring instance for task #{task.id} ('{task.title}') on {target_date}"
                )

        self.db.flush()
        if created_count > 0:
            logger.info(
                f"Created {created_count} recurring task instances for {target_date.isoformat()}"
            )
        return created_count

    def process_unfinished_tasks(self, from_date: date, to_date: date) -> int:
        """
        Alias for carry_forward_tasks.
        """
        return self.carry_forward_tasks(from_date, to_date)

    def carry_forward_tasks(self, from_date: date, to_date: date) -> int:
        """
        Find uncompleted (PENDING) one-time tasks from `from_date` and carry them forward to `to_date`.
        Sets original carried_from_date and updates overdue_days.
        Prevents multiple independent copies of the same task on to_date.
        """
        # Query pending instances on from_date belonging to active ONE_TIME tasks
        pending_instances: list[TaskInstance] = (
            self.db.query(TaskInstance)
            .join(Task, TaskInstance.task_id == Task.id)
            .filter(
                TaskInstance.scheduled_date == from_date,
                TaskInstance.status == TaskStatus.PENDING,
                Task.active == True,
                Task.task_type == TaskType.ONE_TIME,
            )
            .all()
        )

        carried_count = 0
        for prev_instance in pending_instances:
            # Check if an instance already exists for this task on to_date
            existing = (
                self.db.query(TaskInstance)
                .filter_by(
                    task_id=prev_instance.task_id,
                    scheduled_date=to_date,
                )
                .first()
            )

            if not existing:
                original_date = prev_instance.carried_from_date or prev_instance.scheduled_date
                overdue = self.calculate_overdue_days(original_date, to_date)

                new_instance = TaskInstance(
                    task_id=prev_instance.task_id,
                    scheduled_date=to_date,
                    status=TaskStatus.PENDING,
                    carried_from_date=original_date,
                    overdue_days=overdue,
                )
                self.db.add(new_instance)
                carried_count += 1
                logger.debug(
                    f"Carried forward task #{prev_instance.task_id} from {from_date} to {to_date} "
                    f"(original: {original_date}, overdue: {overdue} days)"
                )

        self.db.flush()
        if carried_count > 0:
            logger.info(
                f"Carried forward {carried_count} pending tasks from {from_date} to {to_date}"
            )
        return carried_count

    def process_day(self, target_date: date, previous_date: date | None = None) -> None:
        """
        Execute full lifecycle processing for a single day:
        1. Generate recurring task instances for target_date.
        2. If previous_date is provided, carry forward unfinished tasks from previous_date to target_date.
        """
        # 1. Recurring tasks
        self.generate_recurring_instances(target_date)

        # 2. Carry forward from previous day
        if previous_date is not None and previous_date < target_date:
            self.carry_forward_tasks(from_date=previous_date, to_date=target_date)

    def run_daily_sync(self, today: date | None = None) -> date:
        """
        Main synchronization entrypoint.
        Called whenever the user opens the dashboard or starts the application.

        Logic:
        1. Determine current date `today` (default: date.today()).
        2. Read `last_processed_date` from AppState.
        3. If no prior record, initialize and process `today`.
        4. If `last_processed_date < today`, sequentially process every missed day:
           Example: last=20, today=23 -> processes 21 (from 20), 22 (from 21), 23 (from 22).
        5. If `last_processed_date >= today`, run idempotent check for `today`.
        6. Commit transaction and update `last_processed_date`.
        """
        current_today = today or date.today()
        last_date = self.get_last_processed_date()

        logger.info(f"Running daily sync: last_processed_date={last_date}, today={current_today}")

        try:
            if last_date is None:
                # First run: process today only
                self.process_day(current_today, previous_date=None)
                self.update_last_processed_date(current_today)
                self.db.commit()
                return current_today

            if last_date < current_today:
                # Sequential multi-day processing
                step_date = last_date
                while step_date < current_today:
                    next_date = step_date + timedelta(days=1)
                    logger.info(f"Processing day transition: {step_date} -> {next_date}")
                    self.process_day(target_date=next_date, previous_date=step_date)
                    self.update_last_processed_date(next_date)
                    step_date = next_date

                self.db.commit()
                logger.info(f"Daily sync completed up to {current_today}")
            else:
                # Idempotent pass for current_today (already up to date)
                self.process_day(current_today, previous_date=None)
                self.update_last_processed_date(current_today)
                self.db.commit()

            return current_today

        except SQLAlchemyError as e:
            self.db.rollback()
            logger.error(f"Error during daily sync: {e}", exc_info=True)
            raise e
