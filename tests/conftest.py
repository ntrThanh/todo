import pytest
from sqlalchemy.orm import Session

from app.database.session import SessionLocal, init_db
from app.main import app
from app.models.user import User
from app.routers.auth import get_current_user, get_current_user_optional


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    init_db()
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email="test@example.com").first()
        if not user:
            user = User(
                email="test@example.com",
                username="testuser",
                full_name="Test User",
                password_hash="$2b$12$e8YkYgD3xL9v6j.0w0Pq8uUv31M4wM11xT7mO3W5J/e1c4T6n.6y.",
                is_active=True,
                is_verified=True,
                failed_login_attempts=0,
                must_reset_password=False,
            )
            db.add(user)
            db.commit()
            db.refresh(user)
    finally:
        db.close()


@pytest.fixture(autouse=True)
def override_auth_for_tests():
    db: Session = SessionLocal()
    user = db.query(User).filter_by(email="test@example.com").first()

    def fake_get_current_user():
        return user

    def fake_get_current_user_optional():
        return user

    app.dependency_overrides[get_current_user] = fake_get_current_user
    app.dependency_overrides[get_current_user_optional] = fake_get_current_user_optional

    yield

    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_current_user_optional, None)
    db.close()
