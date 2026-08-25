from fastapi.testclient import TestClient

from app.core.config import settings
from app.database.session import SessionLocal
from app.main import app
from app.models.category import Category
from app.models.user import User
from app.routers.auth import get_current_user, get_current_user_optional
from app.services.auth_service import AuthService

client = TestClient(app, follow_redirects=False)


def test_register_user_flow():
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(get_current_user_optional, None)

    email = "newuser@example.com"
    # Clean up if exists
    db = SessionLocal()
    try:
        existing = db.query(User).filter_by(email=email).first()
        if existing:
            db.delete(existing)
            db.commit()
    finally:
        db.close()

    # 1. Register successfully
    resp = client.post(
        "/auth/register",
        data={
            "email": email,
            "password": "securepassword123",
            "confirm_password": "securepassword123",
            "full_name": "New User",
        },
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/"
    assert settings.COOKIE_NAME in resp.cookies

    # Check user in DB
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=email).first()
        assert user is not None
        assert user.full_name == "New User"
        assert user.failed_login_attempts == 0
        assert user.must_reset_password is False

        # Verify initial categories created for user
        cats = db.query(Category).filter_by(user_id=user.id).all()
        assert len(cats) >= 3
    finally:
        db.close()


def test_register_duplicate_email():
    email = "duplicate@example.com"
    db = SessionLocal()
    try:
        service = AuthService(db)
        if not service.get_user_by_email(email):
            client.post(
                "/auth/register",
                data={
                    "email": email,
                    "password": "password123",
                    "confirm_password": "password123",
                },
            )
    finally:
        db.close()

    # Try registering again with same email
    resp = client.post(
        "/auth/register",
        data={
            "email": email,
            "password": "differentpass",
            "confirm_password": "differentpass",
        },
    )
    assert resp.status_code == 400
    assert "đã được sử dụng" in resp.text


def test_register_validation_errors():
    # Password mismatch
    resp = client.post(
        "/auth/register",
        data={
            "email": "mismatch@example.com",
            "password": "password123",
            "confirm_password": "different123",
        },
    )
    assert resp.status_code == 400
    assert "không khớp" in resp.text

    # Short password
    resp = client.post(
        "/auth/register",
        data={
            "email": "short@example.com",
            "password": "123",
            "confirm_password": "123",
        },
    )
    assert resp.status_code == 400
    assert "ít nhất 6 ký tự" in resp.text


def test_login_and_5_failed_attempts_lockout_flow():
    email = "lockout_test@example.com"
    password = "correct_password123"

    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=email).first()
        if user:
            db.delete(user)
            db.commit()

        # Register user
        client.post(
            "/auth/register",
            data={
                "email": email,
                "password": password,
                "confirm_password": password,
            },
        )
    finally:
        db.close()

    # 1. Successful login
    resp = client.post(
        "/auth/login",
        data={"email": email, "password": password},
    )
    assert resp.status_code == 303
    assert resp.headers["location"] == "/"

    # 2. Failed attempts 1 to 4
    for i in range(1, 5):
        resp = client.post(
            "/auth/login",
            data={"email": email, "password": "wrong_password"},
        )
        assert resp.status_code == 400
        assert "Mật khẩu không chính xác" in resp.text
        assert f"còn {5 - i} lần thử" in resp.text

    # 3. 5th Failed attempt -> Account Lockout
    resp = client.post(
        "/auth/login",
        data={"email": email, "password": "wrong_password"},
    )
    assert resp.status_code == 400
    assert "đã bị khóa" in resp.text
    assert "Quên mật khẩu" in resp.text

    # 4. Verify DB state: must_reset_password is True
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=email).first()
        assert user.failed_login_attempts >= 5
        assert user.must_reset_password is True
    finally:
        db.close()

    # 5. Even with CORRECT password, login is blocked until reset
    resp = client.post(
        "/auth/login",
        data={"email": email, "password": password},
    )
    assert resp.status_code == 400
    assert "đã bị khóa" in resp.text


def test_forgot_password_and_reset_unlocks_account():
    email = "forgot_flow@example.com"
    initial_pass = "initial_pass123"
    new_pass = "new_strong_pass123"

    # Setup locked account
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=email).first()
        if user:
            db.delete(user)
            db.commit()

        client.post(
            "/auth/register",
            data={"email": email, "password": initial_pass, "confirm_password": initial_pass},
        )
        # Lock account
        user = db.query(User).filter_by(email=email).first()
        user.failed_login_attempts = 5
        user.must_reset_password = True
        db.commit()
    finally:
        db.close()

    # 1. Request forgot password
    resp = client.post("/auth/forgot-password", data={"email": email})
    assert resp.status_code == 200
    assert "đã được gửi" in resp.text

    # 2. Get reset token from DB
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=email).first()
        reset_token = user.reset_password_token
        assert reset_token is not None
    finally:
        db.close()

    # 3. Access reset password page
    resp = client.get(f"/auth/reset-password?token={reset_token}")
    assert resp.status_code == 200
    assert "Đặt lại Mật khẩu mới" in resp.text

    # 4. Submit new password
    resp = client.post(
        "/auth/reset-password",
        data={
            "token": reset_token,
            "new_password": new_pass,
            "confirm_password": new_pass,
        },
    )
    assert resp.status_code == 303
    assert "reset_success=1" in resp.headers["location"]

    # 5. Verify account is unlocked in DB
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(email=email).first()
        assert user.failed_login_attempts == 0
        assert user.must_reset_password is False
        assert user.reset_password_token is None
    finally:
        db.close()

    # 6. Login with new password succeeds!
    resp = client.post("/auth/login", data={"email": email, "password": new_pass})
    assert resp.status_code == 303
    assert resp.headers["location"] == "/"


def test_google_user_service():
    db = SessionLocal()
    try:
        service = AuthService(db)
        google_info = {
            "sub": "google_123456789",
            "email": "googleuser@gmail.com",
            "name": "Google User",
            "picture": "https://lh3.googleusercontent.com/a/default-user",
        }
        user = service.authenticate_or_create_google_user(google_info)
        assert user is not None
        assert user.email == "googleuser@gmail.com"
        assert user.google_id == "google_123456789"
        assert user.avatar_url == "https://lh3.googleusercontent.com/a/default-user"
        assert user.is_active is True
        assert user.must_reset_password is False

        # Calling again returns same user
        user_again = service.authenticate_or_create_google_user(google_info)
        assert user_again.id == user.id
    finally:
        db.close()


def test_logout_endpoint():
    resp = client.get("/auth/logout")
    assert resp.status_code == 303
    assert resp.headers["location"] == "/auth/login"
