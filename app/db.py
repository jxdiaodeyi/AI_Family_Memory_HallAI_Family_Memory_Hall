from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DEFAULT_DB_PATH = DATA_DIR / "ai_memoirs.db"


class Base(DeclarativeBase):
    pass


def build_sqlite_url(db_path: Path | None = None) -> str:
    target = db_path or DEFAULT_DB_PATH
    return f"sqlite:///{target.as_posix()}"


def create_session_factory(database_url: str | None = None) -> sessionmaker:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        database_url or build_sqlite_url(),
        connect_args={"check_same_thread": False},
    )
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def ensure_schema_compatibility(session_factory: sessionmaker) -> None:
    engine = session_factory.kw["bind"]
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    if "memoir_owners" not in tables:
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    CREATE TABLE memoir_owners (
                        id INTEGER PRIMARY KEY,
                        name VARCHAR(120) NOT NULL UNIQUE,
                        created_at DATETIME NOT NULL
                    )
                    """
                )
            )
            conn.execute(text("CREATE INDEX ix_memoir_owners_id ON memoir_owners (id)"))
            conn.execute(text("CREATE INDEX ix_memoir_owners_name ON memoir_owners (name)"))
        tables.add("memoir_owners")

    if "memory_records" in tables:
        columns = {column["name"] for column in inspector.get_columns("memory_records")}
        if "owner_id" not in columns:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE memory_records ADD COLUMN owner_id INTEGER"))

