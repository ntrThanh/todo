from datetime import UTC, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.security import generate_reset_token, hash_password, verify_password
from app.models.category import Category
from app.models.user import User
from app.schemas.user import UserCreate
from app.services.email_service import EmailService


class AuthService:
    def __init__(self, db: Session):
        self.db = db

    def get_user_by_email(self, email: str) -> User | None:
        return self.db.query(User).filter(func.lower(User.email) == email.strip().lower()).first()

    def get_user_by_id(self, user_id: int) -> User | None:
        return self.db.query(User).filter(User.id == user_id).first()

    def register_user(self, data: UserCreate) -> User:
        clean_email = data.email.strip().lower()
        existing = self.get_user_by_email(clean_email)
        if existing:
            raise ValueError("Email này đã được sử dụng. Vui lòng đăng nhập hoặc dùng email khác.")

        hashed_pwd = hash_password(data.password)
        username = clean_email.split("@")[0]

        user = User(
            email=clean_email,
            username=username,
            full_name=data.full_name or username,
            password_hash=hashed_pwd,
            is_active=True,
            is_verified=True,
            failed_login_attempts=0,
            must_reset_password=False,
        )
        self.db.add(user)
        self.db.flush()

        # Seed initial default categories for the new user
        default_categories = [
            Category(user_id=user.id, name="Công việc", icon="briefcase", color="blue"),
            Category(user_id=user.id, name="Cá nhân", icon="user", color="emerald"),
            Category(user_id=user.id, name="Học tập", icon="book-open", color="amber"),
        ]
        self.db.add_all(default_categories)
        self.db.commit()
        self.db.refresh(user)
        return user

    def authenticate_user(self, email: str, password: str) -> tuple[User | None, str | None]:
        clean_email = email.strip().lower()
        user = self.get_user_by_email(clean_email)

        if not user:
            return None, "Email hoặc mật khẩu không chính xác."

        if not user.is_active:
            return None, "Tài khoản của bạn đã bị tạm khóa hoặc vô hiệu hóa."

        # Check if user is locked out due to 5 failed attempts
        if user.must_reset_password:
            return (
                None,
                "LOCKED_MUST_RESET: Tài khoản của bạn đã bị khóa do nhập sai mật khẩu 5 lần liên tiếp. "
                "Vui lòng sử dụng chức năng Quên mật khẩu để khôi phục tài khoản.",
            )

        if not user.password_hash or not verify_password(password, user.password_hash):
            user.failed_login_attempts += 1
            if user.failed_login_attempts >= 5:
                user.must_reset_password = True
                self.db.commit()
                return (
                    None,
                    "LOCKED_MUST_RESET: Bạn đã nhập sai mật khẩu 5 lần liên tiếp. "
                    "Tài khoản của bạn đã bị khóa để bảo mật. "
                    "Vui lòng sử dụng tính năng Quên mật khẩu để đặt lại mật khẩu và mở khóa tài khoản.",
                )

            attempts_left = 5 - user.failed_login_attempts
            self.db.commit()
            return (
                None,
                f"Mật khẩu không chính xác. Bạn còn {attempts_left} lần thử trước khi tài khoản bị khóa.",
            )

        # Successful authentication: reset failed attempts
        user.failed_login_attempts = 0
        self.db.commit()
        self.db.refresh(user)
        return user, None

    def authenticate_or_create_google_user(self, google_userinfo: dict) -> User:
        email = google_userinfo.get("email", "").strip().lower()
        google_id = str(google_userinfo.get("sub") or google_userinfo.get("id") or "")
        name = google_userinfo.get("name")
        picture = google_userinfo.get("picture")

        if not email:
            raise ValueError("Không tìm thấy thông tin email từ tài khoản Google.")

        user = self.get_user_by_email(email)
        if user:
            # Link Google account and update avatar if not present
            user.google_id = google_id
            if picture and not user.avatar_url:
                user.avatar_url = picture
            if name and not user.full_name:
                user.full_name = name
            user.is_verified = True
            user.failed_login_attempts = 0
            user.must_reset_password = False
            self.db.commit()
            self.db.refresh(user)
            return user

        # Create new user via Google
        username = email.split("@")[0]
        user = User(
            email=email,
            username=username,
            full_name=name or username,
            avatar_url=picture,
            google_id=google_id,
            password_hash=None,
            is_active=True,
            is_verified=True,
            failed_login_attempts=0,
            must_reset_password=False,
        )
        self.db.add(user)
        self.db.flush()

        # Seed initial default categories
        default_categories = [
            Category(user_id=user.id, name="Công việc", icon="briefcase", color="blue"),
            Category(user_id=user.id, name="Cá nhân", icon="user", color="emerald"),
            Category(user_id=user.id, name="Học tập", icon="book-open", color="amber"),
        ]
        self.db.add_all(default_categories)
        self.db.commit()
        self.db.refresh(user)
        return user

    def request_password_reset(self, email: str) -> tuple[bool, str]:
        clean_email = email.strip().lower()
        user = self.get_user_by_email(clean_email)
        if not user:
            return (
                True,
                "Nếu email của bạn tồn tại trên hệ thống, hướng dẫn đặt lại mật khẩu đã được gửi.",
            )

        token = generate_reset_token()
        now = datetime.now(UTC)
        user.reset_password_token = token
        user.reset_token_expires_at = now + timedelta(minutes=15)
        self.db.commit()

        EmailService.send_password_reset_email(user.email, token, user.full_name)
        return (
            True,
            "Hướng dẫn đặt lại mật khẩu đã được gửi đến email của bạn. Vui lòng kiểm tra hộp thư.",
        )

    def reset_password_with_token(self, token: str, new_password: str) -> tuple[bool, str]:
        if not token or not token.strip():
            return False, "Mã đặt lại mật khẩu không hợp lệ."

        user = self.db.query(User).filter(User.reset_password_token == token.strip()).first()
        if not user:
            return False, "Liên kết đặt lại mật khẩu không hợp lệ hoặc đã được sử dụng."

        now = datetime.now(UTC)
        if not user.reset_token_expires_at:
            return False, "Liên kết đặt lại mật khẩu không hợp lệ."

        expires_at = user.reset_token_expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)

        if expires_at < now:
            return (
                False,
                "Liên kết đặt lại mật khẩu đã hết hạn (chỉ có hiệu lực trong 15 phút). Vui lòng yêu cầu lại.",
            )

        user.password_hash = hash_password(new_password)
        user.reset_password_token = None
        user.reset_token_expires_at = None
        user.failed_login_attempts = 0
        user.must_reset_password = False
        self.db.commit()

        return True, "Mật khẩu đã được đặt lại thành công! Bạn có thể đăng nhập ngay bây giờ."
