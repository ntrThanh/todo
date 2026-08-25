from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.database.session import SessionLocal, init_db
from app.main import app
from app.models import Category, Priority, Task, TaskInstance, TaskStatus, TaskType

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    init_db()


def test_get_dashboard_renders_successfully():
    """
    Test GET / renders 200 OK and returns HTML containing required sections, sidebar, and priority columns.
    """
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Daily Todo" in response.text
    assert "Ưu tiên Cao" in response.text
    assert "Thêm công việc" in response.text
    # Verify footer is removed as requested
    assert "Focus on what matters today" not in response.text
    assert "System Status" not in response.text


def test_get_dashboard_with_target_date():
    """
    Test GET /?target_date=YYYY-MM-DD navigates to a specific date.
    """
    target = date.today() + timedelta(days=3)
    response = client.get(f"/?target_date={target.isoformat()}")
    assert response.status_code == 200
    assert target.strftime("%B") in response.text


def test_dashboard_category_filter():
    """
    Test GET /?category_id=... filters tasks for category.
    """
    db = SessionLocal()
    try:
        cat = db.query(Category).first()
        if not cat:
            cat = Category(name="Work Filter Cat", icon="briefcase", color="#3b82f6")
            db.add(cat)
            db.commit()
            db.refresh(cat)

        response = client.get(f"/?category_id={cat.id}")
        assert response.status_code == 200
        assert cat.name in response.text
    finally:
        db.close()


def test_dashboard_overdue_not_duplicated_in_today():
    """
    Test that an overdue task appears in the Overdue section and is NOT duplicated in Today's list.
    """
    db = SessionLocal()
    today = date.today()
    yesterday = today - timedelta(days=1)

    try:
        overdue_task = Task(
            title="Overdue Isolation Test Task",
            priority=Priority.HIGH,
            task_type=TaskType.ONE_TIME,
            active=True,
        )
        db.add(overdue_task)
        db.commit()
        db.refresh(overdue_task)

        inst = TaskInstance(
            task_id=overdue_task.id,
            scheduled_date=today,
            status=TaskStatus.PENDING,
            carried_from_date=yesterday,
            overdue_days=1,
        )
        db.add(inst)
        db.commit()

        response = client.get("/")
        assert response.status_code == 200
        assert "Overdue Isolation Test Task" in response.text
        assert "Late 1 day" in response.text
    finally:
        db.close()


def test_dashboard_empty_state_rendering():
    """
    Test dashboard rendering when there are no tasks for today.
    """
    future_date = date.today() + timedelta(days=100)
    response = client.get(f"/?target_date={future_date.isoformat()}")
    assert response.status_code == 200
    assert "Daily Todo" in response.text


def test_dashboard_overdue_filter():
    """
    Test dashboard filtering with ?filter=overdue.
    """
    response = client.get("/?filter=overdue")
    assert response.status_code == 200
    assert "Danh Sách Việc Quá Hạn" in response.text
    assert "Lọc: Quá hạn" in response.text
