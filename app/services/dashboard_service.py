import logging
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models import (
    Category,
    Priority,
    Task,
    TaskInstance,
    TaskStatus,
)
from app.services.task_engine import TaskEngine

logger = logging.getLogger("dashboard_service")

PRIORITY_WEIGHT = {
    Priority.HIGH: 3,
    Priority.MEDIUM: 2,
    Priority.LOW: 1,
}

DAY_NAMES_VI = ["Th 2", "Th 3", "Th 4", "Th 5", "Th 6", "Th 7", "CN"]


class DashboardService:
    """
    Service layer providing aggregated, sorted data for the Daily Dashboard & Week View.
    """

    def __init__(self, db: Session, user_id: int | None = None):
        self.db = db
        self.user_id = user_id

    def get_dashboard_data(
        self,
        target_date: date | None = None,
        category_id: int | None = None,
        filter_type: str | None = None,
    ) -> dict[str, Any]:
        today = date.today()
        is_overdue_filter = filter_type == "overdue"
        active_date = today if is_overdue_filter else (target_date or today)
        is_today = active_date == today

        # 1. First run the Task Engine synchronization
        engine = TaskEngine(self.db)
        engine.run_daily_sync(today=today)

        # 2. Greeting & Date Formatting
        now = datetime.now()
        hour = now.hour
        if is_overdue_filter:
            greeting = "Việc quá hạn"
        elif hour < 12:
            greeting = "Good morning"
        elif hour < 18:
            greeting = "Good afternoon"
        else:
            greeting = "Good evening"

        # Format date
        try:
            day_str = active_date.strftime("%#d")
        except ValueError:
            day_str = active_date.strftime("%d").lstrip("0")
        formatted_date = f"{active_date.strftime('%A, %B')} {day_str}"

        # 3. Calculate 7 days for the Week Strip
        start_of_week = active_date - timedelta(days=active_date.weekday())
        end_of_week = start_of_week + timedelta(days=6)
        prev_week_date = active_date - timedelta(days=7)
        next_week_date = active_date + timedelta(days=7)

        # Query all instances in this week range for the day pills
        week_query = (
            self.db.query(TaskInstance)
            .join(Task, TaskInstance.task_id == Task.id)
            .filter(
                TaskInstance.scheduled_date >= start_of_week,
                TaskInstance.scheduled_date <= end_of_week,
            )
        )
        if self.user_id is not None:
            week_query = week_query.filter(
                or_(Task.user_id == self.user_id, Task.user_id.is_(None))
            )

        week_instances = week_query.all()

        week_counts: dict[date, dict[str, int]] = {}
        for inst in week_instances:
            if inst.scheduled_date not in week_counts:
                week_counts[inst.scheduled_date] = {"total": 0, "completed": 0}
            week_counts[inst.scheduled_date]["total"] += 1
            if inst.status == TaskStatus.COMPLETED:
                week_counts[inst.scheduled_date]["completed"] += 1

        week_days = []
        for i in range(7):
            d = start_of_week + timedelta(days=i)
            c = week_counts.get(d, {"total": 0, "completed": 0})
            week_days.append(
                {
                    "date": d,
                    "iso_date": d.isoformat(),
                    "day_name": DAY_NAMES_VI[i],
                    "day_number": d.day,
                    "is_selected": (d == active_date),
                    "is_today": (d == today),
                    "total_tasks": c["total"],
                    "completed_tasks": c["completed"],
                }
            )

        # 4. Query TaskInstances for the active_date
        query = (
            self.db.query(TaskInstance)
            .join(Task, TaskInstance.task_id == Task.id)
            .filter(TaskInstance.scheduled_date == active_date)
        )

        if self.user_id is not None:
            query = query.filter(or_(Task.user_id == self.user_id, Task.user_id.is_(None)))

        if category_id is not None:
            query = query.filter(Task.category_id == category_id)

        all_instances: list[TaskInstance] = query.all()

        overdue_tasks: list[TaskInstance] = []
        today_tasks: list[TaskInstance] = []

        for inst in all_instances:
            if is_today and inst.status == TaskStatus.PENDING and inst.overdue_days > 0:
                overdue_tasks.append(inst)
            else:
                today_tasks.append(inst)

        # 5. Sorting Overdue Tasks
        overdue_tasks.sort(
            key=lambda inst: (
                -inst.overdue_days,
                -PRIORITY_WEIGHT.get(inst.task.priority, 0),
                inst.created_at,
            )
        )

        # 6. Sorting Today's Tasks
        today_tasks.sort(
            key=lambda inst: (
                1
                if inst.status == TaskStatus.COMPLETED
                else (2 if inst.status == TaskStatus.SKIPPED else 0),
                -PRIORITY_WEIGHT.get(inst.task.priority, 0),
                inst.created_at,
            )
        )

        # 6.1 Grouping by Priority Columns for Kanban view
        if is_overdue_filter:
            high_tasks = [inst for inst in overdue_tasks if inst.task.priority == Priority.HIGH]
            medium_tasks = [inst for inst in overdue_tasks if inst.task.priority == Priority.MEDIUM]
            low_tasks = [inst for inst in overdue_tasks if inst.task.priority == Priority.LOW]
            total_tasks = len(overdue_tasks)
            completed_tasks = 0
            progress_percentage = 0
        else:
            high_tasks = [inst for inst in today_tasks if inst.task.priority == Priority.HIGH]
            medium_tasks = [inst for inst in today_tasks if inst.task.priority == Priority.MEDIUM]
            low_tasks = [inst for inst in today_tasks if inst.task.priority == Priority.LOW]
            total_tasks = len(all_instances)
            completed_tasks = sum(
                1 for inst in all_instances if inst.status == TaskStatus.COMPLETED
            )
            progress_percentage = int(completed_tasks / total_tasks * 100) if total_tasks > 0 else 0

        # 8. Categories with task counts
        cat_query = self.db.query(Category)
        if self.user_id is not None:
            cat_query = cat_query.filter(
                or_(Category.user_id == self.user_id, Category.user_id.is_(None))
            )
        categories = cat_query.order_by(Category.name).all()

        categories_with_count = []
        for cat in categories:
            t_query = self.db.query(func.count(Task.id)).filter(
                Task.category_id == cat.id, Task.active.is_(True)
            )
            if self.user_id is not None:
                t_query = t_query.filter(or_(Task.user_id == self.user_id, Task.user_id.is_(None)))
            count = t_query.scalar() or 0
            categories_with_count.append(
                {
                    "id": cat.id,
                    "name": cat.name,
                    "icon": cat.icon,
                    "color": cat.color,
                    "task_count": count,
                    "is_selected": (category_id == cat.id),
                }
            )

        # Overdue count total across all pending tasks
        overdue_count_query = (
            self.db.query(func.count(TaskInstance.id))
            .join(Task, TaskInstance.task_id == Task.id)
            .filter(
                TaskInstance.scheduled_date == today,
                TaskInstance.status == TaskStatus.PENDING,
                TaskInstance.overdue_days > 0,
            )
        )
        if self.user_id is not None:
            overdue_count_query = overdue_count_query.filter(
                or_(Task.user_id == self.user_id, Task.user_id.is_(None))
            )
        total_overdue_count = overdue_count_query.scalar() or 0

        return {
            "today": today,
            "active_date": active_date,
            "is_today": is_today,
            "is_overdue_filter": is_overdue_filter,
            "formatted_date": formatted_date,
            "greeting": greeting,
            "total_tasks": total_tasks,
            "completed_tasks": completed_tasks,
            "progress_percentage": progress_percentage,
            "overdue_tasks": overdue_tasks,
            "today_tasks": today_tasks,
            "high_tasks": high_tasks,
            "medium_tasks": medium_tasks,
            "low_tasks": low_tasks,
            "week_days": week_days,
            "prev_week_date": prev_week_date.isoformat(),
            "next_week_date": next_week_date.isoformat(),
            "categories": categories,
            "categories_with_count": categories_with_count,
            "selected_category_id": category_id,
            "total_overdue_count": total_overdue_count,
        }
