from collections.abc import AsyncIterator
from pathlib import Path

from sqlalchemy import URL, event
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)


BACKEND_DIR = Path(__file__).resolve().parents[2]
STORAGE_DIR = BACKEND_DIR / "storage"
DATABASE_PATH = STORAGE_DIR / "clearnotes.db"


def _ensure_storage_directory(storage_dir: Path) -> None:
    storage_dir.mkdir(parents=True, exist_ok=True)


def _database_url(database_path: Path) -> URL:
    return URL.create(
        drivername="sqlite+aiosqlite",
        database=str(database_path),
    )


# The directory is prepared at import time, while SQLite creates the file lazily
# when the engine first opens a connection.
_ensure_storage_directory(STORAGE_DIR)

engine = create_async_engine(_database_url(DATABASE_PATH))


@event.listens_for(engine.sync_engine, "connect")
def _enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with AsyncSessionLocal() as session:
        yield session
