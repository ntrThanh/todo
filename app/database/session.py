from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.database.base import Base


def _ensure_sqlite_dir_exists(database_url: str) -> None:
    """
    Ensure the parent directory for the SQLite database file exists.
    Supports formats like 'sqlite:///./data/todo.db' or 'sqlite:////absolute/path/todo.db'.
    """
    if database_url.startswith("sqlite:///"):
        db_path_str = database_url.replace("sqlite:///", "")
        if db_path_str and db_path_str != ":memory:":
            db_path = Path(db_path_str).resolve()
            db_path.parent.mkdir(parents=True, exist_ok=True)


# Ensure database directory exists before engine connection
_ensure_sqlite_dir_exists(settings.DATABASE_URL)

# SQLite multi-threading support
connect_args = {"check_same_thread": False} if settings.DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=settings.DEBUG,
)


@event.listens_for(Engine, "connect")
def set_sqlite_pragma(dbapi_connection, connection_record):
    """
    Configure SQLite pragmas for performance, integrity, and single-user personal app:
    - foreign_keys=ON: Enforce foreign key constraints.
    - journal_mode=WAL: Write-Ahead Logging for faster concurrent reads and atomic writes.
    - synchronous=NORMAL: Safe and fast with WAL mode.
    """
    if settings.DATABASE_URL.startswith("sqlite"):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA synchronous=NORMAL")
        cursor.close()


SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


def _run_sqlite_migrations(db_engine) -> None:
    if not settings.DATABASE_URL.startswith("sqlite"):
        return
    with db_engine.connect() as conn:
        # Check categories table
        res = conn.execute(text("PRAGMA table_info(categories)")).fetchall()
        cols = {row[1] for row in res}
        if res and "user_id" not in cols:
            conn.execute(
                text(
                    "ALTER TABLE categories ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE CASCADE"
                )
            )
            conn.commit()

        # Check tasks table
        res = conn.execute(text("PRAGMA table_info(tasks)")).fetchall()
        cols = {row[1] for row in res}
        if res and "user_id" not in cols:
            conn.execute(
                text(
                    "ALTER TABLE tasks ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE CASCADE"
                )
            )
            conn.commit()

        # Check users table
        res = conn.execute(text("PRAGMA table_info(users)")).fetchall()
        cols = {row[1] for row in res}
        if res:
            new_user_cols = [
                ("email", "VARCHAR(255)"),
                ("full_name", "VARCHAR(255)"),
                ("avatar_url", "VARCHAR(500)"),
                ("google_id", "VARCHAR(100)"),
                ("is_active", "BOOLEAN DEFAULT 1"),
                ("is_verified", "BOOLEAN DEFAULT 0"),
                ("failed_login_attempts", "INTEGER DEFAULT 0"),
                ("must_reset_password", "BOOLEAN DEFAULT 0"),
                ("reset_password_token", "VARCHAR(255)"),
                ("reset_token_expires_at", "TIMESTAMP"),
                ("updated_at", "TIMESTAMP"),
            ]
            for col_name, col_type in new_user_cols:
                if col_name not in cols:
                    try:
                        conn.execute(text(f"ALTER TABLE users ADD COLUMN {col_name} {col_type}"))
                        conn.commit()
                    except Exception:
                        pass


def init_db() -> None:
    """
    Create database tables on application startup.
    """
    import app.models  # noqa: F401 - ensure all models are registered on Base.metadata

    _ensure_sqlite_dir_exists(settings.DATABASE_URL)
    Base.metadata.create_all(bind=engine)
    _run_sqlite_migrations(engine)


def get_db() -> Generator[Session, None, None]:
    """
    FastAPI dependency that provides a transactional database session per request.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
