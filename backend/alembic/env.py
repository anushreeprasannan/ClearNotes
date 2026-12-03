"""Alembic migration environment for the ClearNotes async SQLite database."""
import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

from app.db.base import Base
from app.db.session import DATABASE_PATH, _database_url, engine
import app.models  # noqa: F401 - imports all models into Base.metadata


config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata
database_url = _database_url(DATABASE_PATH)


def _context_options() -> dict:
    return {
        "target_metadata": target_metadata,
        "compare_type": True,
        # Model defaults are Python-side; compare only explicitly declared
        # server defaults if the schema introduces any in the future.
        "compare_server_default": False,
        "user_module_prefix": "app.db.types.",
        "render_as_batch": True,
    }


def run_migrations_offline() -> None:
    """Render migration SQL using the same URL without opening a connection."""
    context.configure(
        url=database_url.render_as_string(hide_password=False),
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        **_context_options(),
    )

    with context.begin_transaction():
        context.run_migrations()


def _run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, **_context_options())

    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Run migrations on the application's async engine and dispose it."""
    try:
        async with engine.connect() as connection:
            await connection.run_sync(_run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
