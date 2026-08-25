"""
Seed script to initialize sample data for Personal Daily Todo App.
Usage:
    python scripts/seed_data.py
"""

import sys
from datetime import date, datetime, timedelta
from pathlib import Path

# Fix Windows console UTF-8 output
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

# Ensure project root is in sys.path
BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from app.database.session import SessionLocal, init_db
from app.models import (
    AppState,
    Category,
    Priority,
    RepeatType,
    Task,
    TaskInstance,
    TaskStatus,
    TaskType,
    User,
)


def seed_database():
    print("Initializing database tables...")
    init_db()

    db = SessionLocal()
    try:
        # 1. Seed User
        existing_user = db.query(User).filter_by(username="admin").first()
        if not existing_user:
            user = User(
                username="admin",
                password_hash="mock_hash_for_development",
            )
            db.add(user)
            db.commit()
            db.refresh(user)
            print(f"Created default user: {user.username}")
        else:
            user = existing_user
            print(f"User '{user.username}' already exists.")

        # 2. Seed Categories
        category_data = [
            {"name": "Công việc", "icon": "briefcase", "color": "blue"},
            {"name": "Cá nhân", "icon": "user", "color": "emerald"},
            {"name": "Sức khỏe", "icon": "heart-pulse", "color": "rose"},
            {"name": "Học tập", "icon": "book-open", "color": "purple"},
        ]

        categories = {}
        for cat_info in category_data:
            cat = db.query(Category).filter_by(name=cat_info["name"]).first()
            if not cat:
                cat = Category(
                    name=cat_info["name"],
                    icon=cat_info["icon"],
                    color=cat_info["color"],
                )
                db.add(cat)
                db.commit()
                db.refresh(cat)
                print(f"Created Category: {cat.name}")
            categories[cat.name] = cat

        today = date.today()
        yesterday = today - timedelta(days=1)

        # 3. Seed Tasks
        # Task 1: One-time Task (High Priority)
        task_work = db.query(Task).filter_by(title="Nộp báo cáo tổng kết tuần").first()
        if not task_work:
            task_work = Task(
                title="Nộp báo cáo tổng kết tuần",
                description="Tổng hợp dữ liệu KPI và gửi cho quản lý qua email.",
                priority=Priority.HIGH,
                category_id=categories["Công việc"].id,
                task_type=TaskType.ONE_TIME,
                repeat_type=RepeatType.NONE,
                active=True,
            )
            db.add(task_work)
            db.commit()
            db.refresh(task_work)
            print(f"Created One-time Task: {task_work.title}")

        # Task 2: Daily Recurring Task (Medium Priority)
        task_health = db.query(Task).filter_by(title="Chạy bộ 30 phút buổi sáng").first()
        if not task_health:
            task_health = Task(
                title="Chạy bộ 30 phút buổi sáng",
                description="Duy trì thể lực và khởi động ngày mới năng lượng.",
                priority=Priority.MEDIUM,
                category_id=categories["Sức khỏe"].id,
                task_type=TaskType.RECURRING,
                repeat_type=RepeatType.DAILY,
                active=True,
            )
            db.add(task_health)
            db.commit()
            db.refresh(task_health)
            print(f"Created Daily Task: {task_health.title}")

        # Task 3: Weekly Recurring Task (Low Priority)
        task_study = db.query(Task).filter_by(title="Đọc 1 chương sách chuyên ngành").first()
        if not task_study:
            task_study = Task(
                title="Đọc 1 chương sách chuyên ngành",
                description="Đọc sách System Design & Architecture.",
                priority=Priority.LOW,
                category_id=categories["Học tập"].id,
                task_type=TaskType.RECURRING,
                repeat_type=RepeatType.WEEKLY,
                active=True,
            )
            db.add(task_study)
            db.commit()
            db.refresh(task_study)
            print(f"Created Weekly Task: {task_study.title}")

        # Task 4: Carried forward task from yesterday
        task_personal = db.query(Task).filter_by(title="Xem lại kế hoạch chi tiêu tháng").first()
        if not task_personal:
            task_personal = Task(
                title="Xem lại kế hoạch chi tiêu tháng",
                description="Cân đối ngân sách cá nhân và các khoản tiết kiệm.",
                priority=Priority.MEDIUM,
                category_id=categories["Cá nhân"].id,
                task_type=TaskType.ONE_TIME,
                repeat_type=RepeatType.NONE,
                active=True,
            )
            db.add(task_personal)
            db.commit()
            db.refresh(task_personal)
            print(f"Created Task for Carry-forward: {task_personal.title}")

        # 4. Seed Task Instances
        # Instance 1: One-time task for today (PENDING)
        inst1 = db.query(TaskInstance).filter_by(task_id=task_work.id, scheduled_date=today).first()
        if not inst1:
            inst1 = TaskInstance(
                task_id=task_work.id,
                scheduled_date=today,
                status=TaskStatus.PENDING,
            )
            db.add(inst1)

        # Instance 2: Daily task for today (COMPLETED)
        inst2 = (
            db.query(TaskInstance).filter_by(task_id=task_health.id, scheduled_date=today).first()
        )
        if not inst2:
            inst2 = TaskInstance(
                task_id=task_health.id,
                scheduled_date=today,
                status=TaskStatus.COMPLETED,
                completed_at=datetime.now(),
            )
            db.add(inst2)

        # Instance 3: Carried-over task from yesterday (PENDING with overdue_days=1)
        inst3 = (
            db.query(TaskInstance).filter_by(task_id=task_personal.id, scheduled_date=today).first()
        )
        if not inst3:
            inst3 = TaskInstance(
                task_id=task_personal.id,
                scheduled_date=today,
                status=TaskStatus.PENDING,
                carried_from_date=yesterday,
                overdue_days=1,
            )
            db.add(inst3)

        # 5. Seed AppState
        app_state = db.query(AppState).filter_by(key="last_rollover_date").first()
        if not app_state:
            app_state = AppState(
                key="last_rollover_date",
                value=str(today),
            )
            db.add(app_state)

        db.commit()
        print("Seed data completed successfully!")

        # Print summary
        total_users = db.query(User).count()
        total_categories = db.query(Category).count()
        total_tasks = db.query(Task).count()
        total_instances = db.query(TaskInstance).count()
        print("\n--- DATABASE SUMMARY ---")
        print(f"Users: {total_users}")
        print(f"Categories: {total_categories}")
        print(f"Tasks (Templates): {total_tasks}")
        print(f"Task Instances (Daily): {total_instances}")

    finally:
        db.close()


if __name__ == "__main__":
    seed_database()
