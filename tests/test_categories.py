from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.database.session import SessionLocal, init_db
from app.main import app
from app.models import Category, Task

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def setup_db():
    init_db()


def test_list_categories():
    """
    Test GET /categories returns 200 and list of categories.
    """
    response = client.get("/categories")
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) >= 1


def test_get_category_manager_modal():
    """
    Test GET /categories/manager returns 200 and HTML modal.
    """
    response = client.get("/categories/manager", headers={"HX-Request": "true"})
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Quản lý danh mục" in response.text


def test_create_category_json_success():
    """
    Test POST /categories with JSON body creates category successfully.
    """
    cat_name = f"Test Category {date.today().isoformat()}"
    db = SessionLocal()
    try:
        existing = db.query(Category).filter_by(name=cat_name).first()
        if existing:
            db.delete(existing)
            db.commit()
    finally:
        db.close()

    response = client.post(
        "/categories",
        json={"name": cat_name, "icon": "tag", "color": "purple"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["name"] == cat_name
    assert data["icon"] == "tag"
    assert data["color"] == "purple"


def test_create_category_duplicate_name():
    """
    Test POST /categories with duplicate name returns 400 Bad Request.
    """
    db = SessionLocal()
    try:
        first_cat = db.query(Category).first()
        assert first_cat is not None
        cat_name = first_cat.name
    finally:
        db.close()

    response = client.post(
        "/categories",
        json={"name": cat_name},
    )
    assert response.status_code == 400
    assert "đã tồn tại" in response.json()["detail"]


def test_create_category_empty_name():
    """
    Test POST /categories with empty/whitespace name returns 422.
    """
    response = client.post(
        "/categories",
        json={"name": "   "},
    )
    assert response.status_code == 422


def test_create_category_htmx_success():
    """
    Test POST /categories with HTMX form submission returns HTML partial and triggers categoryCreated.
    """
    cat_name = f"HTMX Category {date.today().isoformat()}"
    db = SessionLocal()
    try:
        existing = db.query(Category).filter_by(name=cat_name).first()
        if existing:
            db.delete(existing)
            db.commit()
    finally:
        db.close()

    response = client.post(
        "/categories",
        data={"name": cat_name, "icon": "star", "color": "amber"},
        headers={"HX-Request": "true"},
    )
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert response.headers.get("hx-trigger") == "categoryCreated"
    assert cat_name in response.text


def test_get_edit_category_form():
    """
    Test GET /categories/{id}/edit returns edit form partial.
    """
    db = SessionLocal()
    try:
        cat = Category(name="Cat To Edit Form", icon="coffee", color="rose")
        db.add(cat)
        db.commit()
        db.refresh(cat)
        cat_id = cat.id
    finally:
        db.close()

    response = client.get(f"/categories/{cat_id}/edit", headers={"HX-Request": "true"})
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "Chỉnh sửa danh mục" in response.text
    assert "Cat To Edit Form" in response.text


def test_update_category_json_success():
    """
    Test PUT /categories/{id} with JSON updates category fields.
    """
    import uuid

    uid = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        cat = Category(name=f"Old Name Cat {uid}", icon="folder", color="slate")
        db.add(cat)
        db.commit()
        db.refresh(cat)
        cat_id = cat.id
    finally:
        db.close()

    new_name = f"New Updated Name Cat {uid}"
    response = client.put(
        f"/categories/{cat_id}",
        json={"name": new_name, "icon": "zap", "color": "blue"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["name"] == new_name
    assert data["icon"] == "zap"
    assert data["color"] == "blue"


def test_update_category_htmx_success():
    """
    Test POST /categories/{id}/update with HTMX form returns updated partial and triggers categoryUpdated.
    """
    import uuid

    uid = uuid.uuid4().hex[:8]
    db = SessionLocal()
    try:
        cat = Category(name=f"HTMX Old Cat {uid}", icon="book-open", color="emerald")
        db.add(cat)
        db.commit()
        db.refresh(cat)
        cat_id = cat.id
    finally:
        db.close()

    new_name = f"HTMX Renamed Cat {uid}"
    response = client.post(
        f"/categories/{cat_id}/update",
        data={"name": new_name, "icon": "trophy", "color": "teal"},
        headers={"HX-Request": "true"},
    )
    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert response.headers.get("hx-trigger") == "categoryUpdated"
    assert new_name in response.text


def test_delete_category_preserves_tasks():
    """
    Test deleting a category sets task.category_id to None instead of deleting the task.
    """
    db = SessionLocal()
    try:
        cat = Category(name="Cat To Delete", icon="tag", color="orange")
        db.add(cat)
        db.commit()
        db.refresh(cat)

        task = Task(title="Task Under Cat", category_id=cat.id)
        db.add(task)
        db.commit()
        db.refresh(task)

        cat_id = cat.id
        task_id = task.id
    finally:
        db.close()

    # Delete via HTMX endpoint
    response = client.post(f"/categories/{cat_id}/delete", headers={"HX-Request": "true"})
    assert response.status_code == 200
    assert response.headers.get("hx-trigger") == "categoryDeleted"

    # Verify in DB: category is deleted, but task still exists with category_id = None
    db = SessionLocal()
    try:
        deleted_cat = db.query(Category).filter_by(id=cat_id).first()
        assert deleted_cat is None

        existing_task = db.query(Task).filter_by(id=task_id).first()
        assert existing_task is not None
        assert existing_task.category_id is None
        assert existing_task.title == "Task Under Cat"
    finally:
        db.close()
