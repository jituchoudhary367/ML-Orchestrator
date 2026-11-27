"""
Database session management.
Supports both SQLite (dev) and PostgreSQL (production via Docker).
"""
from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from config import settings

# SQLite needs check_same_thread=False for FastAPI
connect_args = {}
if settings.DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False

engine = create_engine(
    settings.DATABASE_URL,
    connect_args=connect_args,
    echo=settings.DEBUG,
)

# Enable WAL mode for SQLite (better concurrent read/write)
if settings.DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency: yields a DB session and closes it after the request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables():
    """Create all tables (called on app startup) and ensure lightweight column migrations."""
    # Import all models so Base knows about them
    from sqlalchemy import inspect, text
    from app.database.base import Base
    import app.database.models  # noqa: F401
    import app.database.models.user
    import app.database.models.project
    import app.database.models.dataset
    import app.database.models.experiment
    import app.database.models.model
    import app.database.models.workflow
    import app.database.models.harness
    import app.database.models.evidence
    import app.database.models.evaluation
    import app.database.models.notification
    import app.database.models.observability
    import app.events.idempotency
    import app.events.outbox

    Base.metadata.create_all(bind=engine)

    # Lightweight idempotent column migration for existing DBs
    try:
        inspector = inspect(engine)
        if "agent_execution_records" in inspector.get_table_names():
            cols = {c["name"] for c in inspector.get_columns("agent_execution_records")}
            if "llm_records_json" not in cols:
                with engine.begin() as conn:
                    conn.execute(text("ALTER TABLE agent_execution_records ADD COLUMN llm_records_json TEXT"))
    except Exception:
        pass
