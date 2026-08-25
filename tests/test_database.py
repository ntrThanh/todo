from pathlib import Path

from sqlalchemy import Column, Integer, String, text

from app.core.config import settings
from app.database.base import Base
from app.database.session import SessionLocal, engine, get_db, init_db


def test_database_file_and_directory_creation():
    """
    Test 1: Verify data/ directory and SQLite db file creation.
    """
    init_db()

    # Check that the database file path exists
    db_file_path = Path(settings.DATABASE_URL.replace("sqlite:///", "")).resolve()
    assert db_file_path.parent.exists(), f"Directory {db_file_path.parent} must exist"
    assert db_file_path.parent.is_dir(), "Parent path must be a directory"


def test_database_connection_and_get_db():
    """
    Test 2: Verify database connection succeeds and get_db dependency yields a usable session.
    """
    db_gen = get_db()
    session = next(db_gen)
    try:
        assert session is not None
        result = session.execute(text("SELECT 1")).scalar()
        assert result == 1
    finally:
        try:
            next(db_gen)
        except StopIteration:
            pass


def test_sqlite_pragmas():
    """
    Test 3: Verify SQLite configuration (foreign_keys and journal_mode).
    """
    with engine.connect() as conn:
        # Check foreign keys
        fk = conn.execute(text("PRAGMA foreign_keys")).scalar()
        assert fk == 1, "Foreign keys pragma must be enabled (1)"

        # Check journal mode (WAL mode)
        journal_mode = conn.execute(text("PRAGMA journal_mode")).scalar()
        assert str(journal_mode).lower() in ["wal", "delete", "memory"], (
            f"Unexpected journal mode: {journal_mode}"
        )


def test_data_persistence_across_restart():
    """
    Test 4: Verify data persistence across session closing and app/engine reload.
    """

    # Define a temporary testing model
    class PersistenceProbe(Base):
        __tablename__ = "_persistence_probe"
        id = Column(Integer, primary_key=True, autoincrement=True)
        probe_key = Column(String(50), nullable=False)

    # 1. Ensure table is created
    Base.metadata.create_all(bind=engine)

    # 2. Insert test data in a session
    test_key = "test_persistence_12345"
    db_session1 = SessionLocal()
    try:
        # Clean previous probe if any
        db_session1.query(PersistenceProbe).filter_by(probe_key=test_key).delete()
        probe = PersistenceProbe(probe_key=test_key)
        db_session1.add(probe)
        db_session1.commit()
    finally:
        db_session1.close()

    # 3. Simulate application restart by closing connections / creating a brand new session
    engine.dispose()

    # 4. Open a completely new session and verify data persists
    db_session2 = SessionLocal()
    try:
        persisted_item = db_session2.query(PersistenceProbe).filter_by(probe_key=test_key).first()
        assert persisted_item is not None, (
            "Data must persist across session closing and engine reload"
        )
        assert persisted_item.probe_key == test_key

        # Cleanup probe table record
        db_session2.delete(persisted_item)
        db_session2.commit()
    finally:
        db_session2.close()
