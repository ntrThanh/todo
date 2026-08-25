from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.database.session import SessionLocal, init_db
from app.main import app
from app.models import RepeatType, Task, TaskInstance, TaskStatus, TaskType

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    init_db()


def test_htmx_create_task_form_success():
    """
    Test POST /tasks using HTMX form submission returns HTML partial, sets HX-Trigger, and OOB progress.
    """
    form_data = {
        "title": "HTMX Created Task",
        "description": "Created via HTMX Form submission",
        "priority": "high",
        "task_type": "one_time",
        "repeat_type": "none",
        "scheduled_date": str(date.today()),
    }
    response = client.post(
        "/tasks",
        data=form_data,
        headers={"HX-Request": "true"},
    )
    assert response.status_code == 201
    assert "text/html" in response.headers["content-type"]
    assert response.headers.get("hx-trigger") == "taskCreated"
    assert "HTMX Created Task" in response.text
    assert 'hx-swap-oob="true"' in response.text
    assert 'id="progress-container"' in response.text


def test_htmx_create_task_form_validation_error_in_modal():
    """
    Test POST /tasks with invalid empty title returns form partial with error message inside modal.
    """
    form_data = {
        "title": "   ",
        "priority": "medium",
        "task_type": "one_time",
        "repeat_type": "none",
    }
    response = client.post(
        "/tasks",
        data=form_data,
        headers={"HX-Request": "true"},
    )
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert 'id="add-task-error"' in response.text
    assert "trống" in response.text.lower()


def test_htmx_complete_task():
    """
    Test POST /tasks/{id}/complete with HTMX header returns updated task item and OOB progress.
    """
    create_resp = client.post("/tasks", json={"title": "HTMX Complete Target"})
    task_id = create_resp.json()["id"]

    response = client.post(
        f"/tasks/{task_id}/complete",
        headers={"HX-Request": "true"},
    )
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert f'id="task-{task_id}"' in response.text
    assert "line-through" in response.text
    assert 'hx-swap-oob="true"' in response.text
    assert 'id="progress-container"' in response.text


def test_htmx_uncomplete_task():
    """
    Test POST /tasks/{id}/uncomplete with HTMX header reverts task to pending.
    """
    create_resp = client.post("/tasks", json={"title": "HTMX Uncomplete Target"})
    task_id = create_resp.json()["id"]
    client.post(f"/tasks/{task_id}/complete")

    response = client.post(
        f"/tasks/{task_id}/uncomplete",
        headers={"HX-Request": "true"},
    )
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert f'id="task-{task_id}"' in response.text
    assert 'hx-swap-oob="true"' in response.text


def test_htmx_skip_task():
    """
    Test POST /tasks/{id}/skip with HTMX header.
    """
    create_resp = client.post("/tasks", json={"title": "HTMX Skip Target"})
    task_id = create_resp.json()["id"]

    response = client.post(
        f"/tasks/{task_id}/skip",
        headers={"HX-Request": "true"},
    )
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Skipped" in response.text


def test_htmx_get_edit_modal_and_update():
    """
    Test GET /tasks/{id}/edit and POST /tasks/{id}/update with HTMX.
    """
    create_resp = client.post("/tasks", json={"title": "HTMX Edit Target", "priority": "low"})
    task_id = create_resp.json()["id"]

    # 1. GET edit modal partial
    edit_resp = client.get(
        f"/tasks/{task_id}/edit",
        headers={"HX-Request": "true"},
    )
    assert edit_resp.status_code == 200
    assert "text/html" in edit_resp.headers["content-type"]
    assert "HTMX Edit Target" in edit_resp.text
    assert f'hx-post="/tasks/{task_id}/update"' in edit_resp.text

    # 2. POST update via HTMX form
    update_form = {
        "title": "HTMX Updated Title",
        "description": "Updated description",
        "priority": "high",
    }
    update_resp = client.post(
        f"/tasks/{task_id}/update",
        data=update_form,
        headers={"HX-Request": "true"},
    )
    assert update_resp.status_code == 200
    assert "text/html" in update_resp.headers["content-type"]
    assert update_resp.headers.get("hx-trigger") == "taskUpdated"
    assert "HTMX Updated Title" in update_resp.text
    assert "High" in update_resp.text


def test_htmx_edit_modal_validation_error():
    """
    Test POST /tasks/{id}/update with empty title returns modal partial with error message.
    """
    create_resp = client.post("/tasks", json={"title": "HTMX Edit Error Target"})
    task_id = create_resp.json()["id"]

    update_resp = client.post(
        f"/tasks/{task_id}/update",
        data={"title": "   "},
        headers={"HX-Request": "true"},
    )
    assert update_resp.status_code == 200
    assert "text/html" in update_resp.headers["content-type"]
    assert 'id="edit-task-error"' in update_resp.text
    assert "trống" in update_resp.text.lower()


def test_safe_edit_recurring_rule_preserves_history():
    """
    Test that updating repeat rule on a recurring task does NOT corrupt past completed instances.
    """
    db = SessionLocal()
    yesterday = date.today() - timedelta(days=1)

    try:
        # 1. Create a daily recurring task
        task = Task(
            title="Safe History Recurring Task",
            task_type=TaskType.RECURRING,
            repeat_type=RepeatType.DAILY,
            active=True,
        )
        db.add(task)
        db.commit()
        db.refresh(task)

        # 2. Create yesterday's completed instance
        past_inst = TaskInstance(
            task_id=task.id,
            scheduled_date=yesterday,
            status=TaskStatus.COMPLETED,
            completed_at=yesterday,
        )
        db.add(past_inst)
        db.commit()
        past_inst_id = past_inst.id

        # 3. Update repeat_type from DAILY to WEEKLY
        update_resp = client.post(
            f"/tasks/{task.id}/update",
            data={
                "title": "Safe History Recurring Task",
                "repeat_type": "weekly",
                "priority": "high",
            },
            headers={"HX-Request": "true"},
        )
        assert update_resp.status_code == 200

        # 4. Verify past instance is completely intact
        db.expire_all()
        checked_inst = db.query(TaskInstance).filter_by(id=past_inst_id).first()
        assert checked_inst.status == TaskStatus.COMPLETED
        assert checked_inst.scheduled_date == yesterday

        # 5. Verify task repeat_type is updated for the future
        checked_task = db.query(Task).filter_by(id=task.id).first()
        assert checked_task.repeat_type == RepeatType.WEEKLY
    finally:
        db.close()


def test_htmx_delete_task():
    """
    Test POST /tasks/{id}/delete with HTMX returns OOB progress and removes task.
    """
    create_resp = client.post("/tasks", json={"title": "HTMX Delete Target"})
    task_id = create_resp.json()["id"]

    del_resp = client.post(
        f"/tasks/{task_id}/delete",
        headers={"HX-Request": "true"},
    )
    assert del_resp.status_code == 200
    assert "text/html" in del_resp.headers["content-type"]
    assert 'id="progress-container"' in del_resp.text
    assert 'hx-swap-oob="true"' in del_resp.text
