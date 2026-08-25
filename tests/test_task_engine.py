from datetime import date, datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.database.session import SessionLocal, init_db
from app.models import (
    Priority,
    RepeatType,
    Task,
    TaskInstance,
    TaskStatus,
    TaskType,
)
from app.services.task_engine import TaskEngine


@pytest.fixture(scope="module", autouse=True)
def setup_database():
    init_db()


@pytest.fixture
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def test_1_daily_recurring_task(db: Session):
    """
    Test 1: Daily recurring task creates independent instances for each day.
    """
    task = Task(
        title="Test Daily Workout",
        priority=Priority.HIGH,
        task_type=TaskType.RECURRING,
        repeat_type=RepeatType.DAILY,
        active=True,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    engine = TaskEngine(db)

    day1 = date(2026, 1, 1)
    day2 = date(2026, 1, 2)

    # Generate for day 1
    engine.generate_daily_recurring_tasks(day1)
    db.commit()

    inst1 = db.query(TaskInstance).filter_by(task_id=task.id, scheduled_date=day1).first()
    assert inst1 is not None
    assert inst1.status == TaskStatus.PENDING
    assert inst1.overdue_days == 0

    # User completes day 1 instance
    inst1.status = TaskStatus.COMPLETED
    inst1.completed_at = datetime.now()
    db.commit()

    # Generate for day 2
    engine.generate_daily_recurring_tasks(day2)
    db.commit()

    inst2 = db.query(TaskInstance).filter_by(task_id=task.id, scheduled_date=day2).first()
    assert inst2 is not None
    assert inst2.id != inst1.id
    # Day 2 is fresh and independent (PENDING)
    assert inst2.status == TaskStatus.PENDING
    # Day 1 remains COMPLETED
    assert inst1.status == TaskStatus.COMPLETED


def test_2_completed_task_does_not_carry_forward(db: Session):
    """
    Test 2: A completed one-time task does NOT carry forward to the next day.
    """
    day1 = date(2026, 2, 1)
    day2 = date(2026, 2, 2)

    task = Task(
        title="Complete Homework",
        priority=Priority.MEDIUM,
        task_type=TaskType.ONE_TIME,
        repeat_type=RepeatType.NONE,
        active=True,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Initial instance on day 1 - COMPLETED
    inst1 = TaskInstance(
        task_id=task.id,
        scheduled_date=day1,
        status=TaskStatus.COMPLETED,
        completed_at=datetime.now(),
    )
    db.add(inst1)
    db.commit()

    engine = TaskEngine(db)
    engine.carry_forward_tasks(from_date=day1, to_date=day2)
    db.commit()

    # Verify no instance created for day 2
    inst2 = db.query(TaskInstance).filter_by(task_id=task.id, scheduled_date=day2).first()
    assert inst2 is None


def test_3_task_overdue_one_day(db: Session):
    """
    Test 3: An uncompleted one-time task carries forward to the next day with overdue_days = 1.
    """
    day1 = date(2026, 3, 1)
    day2 = date(2026, 3, 2)

    task = Task(
        title="Submit Tax Return",
        priority=Priority.HIGH,
        task_type=TaskType.ONE_TIME,
        repeat_type=RepeatType.NONE,
        active=True,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Instance on day 1 (PENDING)
    inst1 = TaskInstance(
        task_id=task.id,
        scheduled_date=day1,
        status=TaskStatus.PENDING,
    )
    db.add(inst1)
    db.commit()

    engine = TaskEngine(db)
    engine.carry_forward_tasks(from_date=day1, to_date=day2)
    db.commit()

    inst2 = db.query(TaskInstance).filter_by(task_id=task.id, scheduled_date=day2).first()
    assert inst2 is not None
    assert inst2.status == TaskStatus.PENDING
    assert inst2.carried_from_date == day1
    assert inst2.overdue_days == 1


def test_4_task_overdue_multiple_days(db: Session):
    """
    Test 4: An uncompleted one-time task across 3 days carries forward with increasing overdue_days.
    """
    day1 = date(2026, 4, 1)
    day2 = date(2026, 4, 2)
    day3 = date(2026, 4, 3)

    task = Task(
        title="Read Architecture Book",
        priority=Priority.LOW,
        task_type=TaskType.ONE_TIME,
        repeat_type=RepeatType.NONE,
        active=True,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    # Day 1 instance
    inst1 = TaskInstance(task_id=task.id, scheduled_date=day1, status=TaskStatus.PENDING)
    db.add(inst1)
    db.commit()

    engine = TaskEngine(db)

    # Carry forward day 1 -> day 2
    engine.carry_forward_tasks(from_date=day1, to_date=day2)
    db.commit()

    inst2 = db.query(TaskInstance).filter_by(task_id=task.id, scheduled_date=day2).first()
    assert inst2 is not None
    assert inst2.carried_from_date == day1
    assert inst2.overdue_days == 1

    # Carry forward day 2 -> day 3
    engine.carry_forward_tasks(from_date=day2, to_date=day3)
    db.commit()

    inst3 = db.query(TaskInstance).filter_by(task_id=task.id, scheduled_date=day3).first()
    assert inst3 is not None
    assert inst3.carried_from_date == day1
    assert inst3.overdue_days == 2


def test_5_multi_day_gap_sync(db: Session):
    """
    Test 5: User did not open app for multiple days (last=2026-08-20, today=2026-08-23).
    Engine must process 21, 22, 23 in exact order.
    """
    day20 = date(2026, 8, 20)
    day21 = date(2026, 8, 21)
    day22 = date(2026, 8, 22)
    day23 = date(2026, 8, 23)

    # 1. Setup recurring task
    daily_task = Task(
        title="Daily Meditation",
        task_type=TaskType.RECURRING,
        repeat_type=RepeatType.DAILY,
        active=True,
    )
    # 2. Setup one-time task created on day 20
    onetime_task = Task(
        title="Train YOLO Model",
        task_type=TaskType.ONE_TIME,
        repeat_type=RepeatType.NONE,
        active=True,
    )
    db.add_all([daily_task, onetime_task])
    db.commit()
    db.refresh(daily_task)
    db.refresh(onetime_task)

    # Day 20 instances
    inst_rec_20 = TaskInstance(
        task_id=daily_task.id, scheduled_date=day20, status=TaskStatus.COMPLETED
    )
    inst_one_20 = TaskInstance(
        task_id=onetime_task.id, scheduled_date=day20, status=TaskStatus.PENDING
    )
    db.add_all([inst_rec_20, inst_one_20])

    # Set last_processed_date = 2026-08-20
    engine = TaskEngine(db)
    engine.update_last_processed_date(day20)
    db.commit()

    # Run daily sync for today = 2026-08-23
    engine.run_daily_sync(today=day23)

    # Verify AppState updated to 2026-08-23
    assert engine.get_last_processed_date() == day23

    # Verify recurring instances created for 21, 22, 23
    for d in [day21, day22, day23]:
        inst = db.query(TaskInstance).filter_by(task_id=daily_task.id, scheduled_date=d).first()
        assert inst is not None, f"Daily recurring instance must exist for {d}"
        assert inst.status == TaskStatus.PENDING

    # Verify one-time task carried forward across all days
    inst_one_21 = (
        db.query(TaskInstance).filter_by(task_id=onetime_task.id, scheduled_date=day21).first()
    )
    assert inst_one_21 is not None
    assert inst_one_21.carried_from_date == day20
    assert inst_one_21.overdue_days == 1

    inst_one_22 = (
        db.query(TaskInstance).filter_by(task_id=onetime_task.id, scheduled_date=day22).first()
    )
    assert inst_one_22 is not None
    assert inst_one_22.carried_from_date == day20
    assert inst_one_22.overdue_days == 2

    inst_one_23 = (
        db.query(TaskInstance).filter_by(task_id=onetime_task.id, scheduled_date=day23).first()
    )
    assert inst_one_23 is not None
    assert inst_one_23.carried_from_date == day20
    assert inst_one_23.overdue_days == 3


def test_6_server_restart_simulation(db: Session):
    """
    Test 6: Simulating app restart / new DB session maintains correct state.
    """
    test_date = date(2026, 9, 15)
    engine1 = TaskEngine(db)
    engine1.update_last_processed_date(test_date)
    db.commit()

    # Simulate restart by creating fresh session & engine
    db.close()
    fresh_session = SessionLocal()
    try:
        engine2 = TaskEngine(fresh_session)
        assert engine2.get_last_processed_date() == test_date
        # Syncing again for the same date returns without errors
        res = engine2.run_daily_sync(today=test_date)
        assert res == test_date
    finally:
        fresh_session.close()


def test_7_refresh_dashboard_multiple_times_idempotency(db: Session):
    """
    Test 7: Calling run_daily_sync multiple times for the same day produces no duplicates.
    """
    today = date(2026, 10, 10)
    task = Task(
        title="Idempotency Test Daily Task",
        task_type=TaskType.RECURRING,
        repeat_type=RepeatType.DAILY,
        active=True,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    engine = TaskEngine(db)

    # Simulate 5 consecutive dashboard refreshes on the same day
    for _ in range(5):
        engine.run_daily_sync(today=today)

    instances = db.query(TaskInstance).filter_by(task_id=task.id, scheduled_date=today).all()
    assert len(instances) == 1, "Exactly 1 instance must exist despite 5 dashboard refreshes"


def test_8_no_duplicate_task_instance(db: Session):
    """
    Test 8: Ensure duplicate instances cannot be inserted on the same day for a task.
    """
    target_date = date(2026, 11, 5)
    task = Task(
        title="Duplicate Check Task",
        task_type=TaskType.ONE_TIME,
        active=True,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    engine = TaskEngine(db)

    # First instance
    inst1 = TaskInstance(task_id=task.id, scheduled_date=target_date, status=TaskStatus.PENDING)
    db.add(inst1)
    db.commit()

    # Attempt carry forward to the same target_date
    carried = engine.carry_forward_tasks(
        from_date=target_date - timedelta(days=1), to_date=target_date
    )
    assert carried == 0

    instances = db.query(TaskInstance).filter_by(task_id=task.id, scheduled_date=target_date).all()
    assert len(instances) == 1
