from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.exc import IntegrityError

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
)


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    init_db()


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def test_create_category_and_tasks(db):
    """
    Test creating a Category and associating Tasks with it.
    """
    cat_name = f"TestCategory_{datetime.now().timestamp()}"
    category = Category(name=cat_name, icon="folder", color="blue")
    db.add(category)
    db.commit()
    db.refresh(category)

    assert category.id is not None
    assert category.name == cat_name

    # Create task attached to category
    task = Task(
        title="Test Task Title",
        description="Test Task Description",
        priority=Priority.HIGH,
        category_id=category.id,
        task_type=TaskType.ONE_TIME,
        repeat_type=RepeatType.NONE,
        active=True,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    assert task.id is not None
    assert task.category.name == cat_name
    assert task in category.tasks


def test_task_instance_unique_constraint(db):
    """
    Test that a task cannot have more than one instance for the same scheduled_date.
    """
    task = Task(
        title=f"Unique Constraint Test Task {datetime.now().timestamp()}",
        priority=Priority.MEDIUM,
        task_type=TaskType.RECURRING,
        repeat_type=RepeatType.DAILY,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    today = date.today()

    # 1. Create first instance for today
    inst1 = TaskInstance(
        task_id=task.id,
        scheduled_date=today,
        status=TaskStatus.PENDING,
    )
    db.add(inst1)
    db.commit()

    # 2. Attempt to create second instance for same task on same day
    inst2 = TaskInstance(
        task_id=task.id,
        scheduled_date=today,
        status=TaskStatus.COMPLETED,
    )
    db.add(inst2)

    with pytest.raises(IntegrityError):
        db.commit()

    db.rollback()


def test_task_instance_cascade_delete(db):
    """
    Test that deleting a parent Task cascades and deletes all its TaskInstances.
    """
    task = Task(
        title=f"Cascade Test Task {datetime.now().timestamp()}",
        priority=Priority.LOW,
        task_type=TaskType.RECURRING,
        repeat_type=RepeatType.DAILY,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Add 2 instances on different dates
    inst1 = TaskInstance(task_id=task.id, scheduled_date=date.today(), status=TaskStatus.PENDING)
    inst2 = TaskInstance(
        task_id=task.id, scheduled_date=date.today() + timedelta(days=1), status=TaskStatus.PENDING
    )
    db.add_all([inst1, inst2])
    db.commit()

    task_id = task.id
    assert db.query(TaskInstance).filter_by(task_id=task_id).count() == 2

    # Delete task
    db.delete(task)
    db.commit()

    # Verify instances are removed
    assert db.query(TaskInstance).filter_by(task_id=task_id).count() == 0


def test_daily_progress_calculation(db):
    """
    Test calculating daily progress stats (completed / total) from TaskInstances.
    """
    target_date = date.today() + timedelta(days=50)  # use distinct future date for test isolation

    task1 = Task(title="Progress Task 1", priority=Priority.MEDIUM)
    task2 = Task(title="Progress Task 2", priority=Priority.MEDIUM)
    task3 = Task(title="Progress Task 3", priority=Priority.MEDIUM)
    db.add_all([task1, task2, task3])
    db.commit()

    # 2 completed, 1 pending
    inst1 = TaskInstance(
        task_id=task1.id,
        scheduled_date=target_date,
        status=TaskStatus.COMPLETED,
        completed_at=datetime.now(),
    )
    inst2 = TaskInstance(
        task_id=task2.id,
        scheduled_date=target_date,
        status=TaskStatus.COMPLETED,
        completed_at=datetime.now(),
    )
    inst3 = TaskInstance(task_id=task3.id, scheduled_date=target_date, status=TaskStatus.PENDING)
    db.add_all([inst1, inst2, inst3])
    db.commit()

    task_ids = [task1.id, task2.id, task3.id]
    # Query statistics for target_date among these tasks
    total = (
        db.query(TaskInstance)
        .filter(TaskInstance.scheduled_date == target_date, TaskInstance.task_id.in_(task_ids))
        .count()
    )
    completed = (
        db.query(TaskInstance)
        .filter(
            TaskInstance.scheduled_date == target_date,
            TaskInstance.status == TaskStatus.COMPLETED,
            TaskInstance.task_id.in_(task_ids),
        )
        .count()
    )

    assert total == 3
    assert completed == 2
    progress_percentage = (completed / total) * 100
    assert round(progress_percentage, 1) == 66.7


def test_app_state_model(db):
    """
    Test AppState key-value storage.
    """
    state = AppState(key="test_setting_key", value="sample_value")
    db.merge(state)
    db.commit()

    saved_state = db.query(AppState).filter_by(key="test_setting_key").first()
    assert saved_state is not None
    assert saved_state.value == "sample_value"
