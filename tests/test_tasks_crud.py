from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.database.session import SessionLocal, init_db
from app.main import app
from app.models import Category

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    init_db()


@pytest.fixture
def sample_category():
    db = SessionLocal()
    try:
        cat = db.query(Category).filter_by(name="CRUD Test Category").first()
        if not cat:
            cat = Category(name="CRUD Test Category", icon="tag", color="emerald")
            db.add(cat)
            db.commit()
            db.refresh(cat)
        return cat.id
    finally:
        db.close()


def test_create_one_time_task(sample_category):
    """
    Test POST /tasks creating a valid one-time task.
    """
    payload = {
        "title": "Học FastAPI và HTMX",
        "description": "Làm bài tập thực hành phần Router và Service Layer",
        "priority": "high",
        "category_id": sample_category,
        "task_type": "one_time",
        "repeat_type": "none",
        "scheduled_date": str(date.today()),
    }
    response = client.post("/tasks", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["id"] is not None
    assert data["title"] == "Học FastAPI và HTMX"
    assert data["priority"] == "high"
    assert data["task_type"] == "one_time"
    assert len(data["instances"]) >= 1
    assert data["instances"][0]["status"] == "pending"


def test_create_recurring_task():
    """
    Test POST /tasks creating a valid daily recurring task.
    """
    payload = {
        "title": "Chạy bộ 5km mỗi ngày",
        "priority": "medium",
        "task_type": "recurring",
        "repeat_type": "daily",
    }
    response = client.post("/tasks", json=payload)
    assert response.status_code == 201
    data = response.json()
    assert data["title"] == "Chạy bộ 5km mỗi ngày"
    assert data["repeat_type"] == "daily"
    assert len(data["instances"]) >= 1


def test_validation_empty_title():
    """
    Test POST /tasks with whitespace/empty title triggers 422 validation error.
    """
    payload = {
        "title": "   ",
        "priority": "low",
        "task_type": "one_time",
    }
    response = client.post("/tasks", json=payload)
    assert response.status_code == 422


def test_validation_recurring_without_repeat_type():
    """
    Test POST /tasks with recurring type but repeat_type='none' triggers 422 error.
    """
    payload = {
        "title": "Invalid Recurring Task",
        "task_type": "recurring",
        "repeat_type": "none",
    }
    response = client.post("/tasks", json=payload)
    assert response.status_code == 422


def test_validation_nonexistent_category():
    """
    Test POST /tasks with non-existent category_id triggers 400 Bad Request.
    """
    payload = {
        "title": "Task with Invalid Category",
        "category_id": 999999,
        "task_type": "one_time",
    }
    response = client.post("/tasks", json=payload)
    assert response.status_code == 400


def test_validation_past_scheduled_date():
    """
    Test POST /tasks with past scheduled_date triggers 422 validation error.
    """
    yesterday = date.today() - timedelta(days=1)
    payload = {
        "title": "Task in the past",
        "task_type": "one_time",
        "scheduled_date": yesterday.isoformat(),
    }
    response = client.post("/tasks", json=payload)
    assert response.status_code == 422
    assert "quá khứ" in response.text


def test_get_task_by_id():
    """
    Test GET /tasks/{id}.
    """
    # 1. Create a task
    create_resp = client.post("/tasks", json={"title": "Get Detail Test Task"})
    task_id = create_resp.json()["id"]

    # 2. Get task detail
    get_resp = client.get(f"/tasks/{task_id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == task_id
    assert get_resp.json()["title"] == "Get Detail Test Task"

    # 3. Non-existent ID returns 404
    not_found_resp = client.get("/tasks/999999")
    assert not_found_resp.status_code == 404


def test_complete_and_uncomplete_task():
    """
    Test POST /tasks/{id}/complete and POST /tasks/{id}/uncomplete.
    """
    # 1. Create task
    task_resp = client.post("/tasks", json={"title": "Complete/Uncomplete Task"})
    task_id = task_resp.json()["id"]

    # 2. Complete task
    comp_resp = client.post(f"/tasks/{task_id}/complete")
    assert comp_resp.status_code == 200
    comp_data = comp_resp.json()
    assert comp_data["status"] == "completed"
    assert comp_data["completed_at"] is not None

    # 3. Uncomplete task
    uncomp_resp = client.post(f"/tasks/{task_id}/uncomplete")
    assert uncomp_resp.status_code == 200
    uncomp_data = uncomp_resp.json()
    assert uncomp_data["status"] == "pending"
    assert uncomp_data["completed_at"] is None


def test_skip_task():
    """
    Test POST /tasks/{id}/skip.
    """
    task_resp = client.post("/tasks", json={"title": "Skip Me Task"})
    task_id = task_resp.json()["id"]

    skip_resp = client.post(f"/tasks/{task_id}/skip")
    assert skip_resp.status_code == 200
    assert skip_resp.json()["status"] == "skipped"


def test_update_task():
    """
    Test POST /tasks/{id}/update.
    """
    task_resp = client.post("/tasks", json={"title": "Original Title", "priority": "low"})
    task_id = task_resp.json()["id"]

    update_payload = {
        "title": "Updated Title",
        "description": "Updated Description",
        "priority": "high",
    }
    update_resp = client.post(f"/tasks/{task_id}/update", json=update_payload)
    assert update_resp.status_code == 200
    data = update_resp.json()
    assert data["title"] == "Updated Title"
    assert data["description"] == "Updated Description"
    assert data["priority"] == "high"


def test_delete_task():
    """
    Test POST /tasks/{id}/delete.
    """
    task_resp = client.post("/tasks", json={"title": "Delete Me Task"})
    task_id = task_resp.json()["id"]

    del_resp = client.post(f"/tasks/{task_id}/delete")
    assert del_resp.status_code == 200
    assert del_resp.json()["success"] is True

    # Verify task no longer exists
    get_resp = client.get(f"/tasks/{task_id}")
    assert get_resp.status_code == 404
