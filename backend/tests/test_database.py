import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from sqlalchemy import URL, event, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import session as database


class DatabaseFoundationTests(unittest.TestCase):
    def test_database_path_and_url_are_backend_relative(self):
        expected_path = (
            Path(database.__file__).resolve().parents[2]
            / "storage"
            / "clearnotes.db"
        )

        self.assertEqual(database.DATABASE_PATH, expected_path)
        self.assertEqual(
            database._database_url(expected_path),
            URL.create("sqlite+aiosqlite", database=str(expected_path)),
        )

    def test_storage_directory_is_created(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            storage_path = Path(temporary_directory) / "nested" / "storage"

            database._ensure_storage_directory(storage_path)

            self.assertTrue(storage_path.is_dir())

    def test_foreign_keys_are_enabled_on_sqlite_connections(self):
        async def check_foreign_keys(database_path: Path) -> None:
            test_engine = create_async_engine(database._database_url(database_path))

            event.listen(
                test_engine.sync_engine,
                "connect",
                database._enable_sqlite_foreign_keys,
            )

            try:
                async with test_engine.connect() as connection:
                    result = await connection.execute(text("PRAGMA foreign_keys"))
                    self.assertEqual(result.scalar_one(), 1)
            finally:
                await test_engine.dispose()

        with tempfile.TemporaryDirectory() as temporary_directory:
            asyncio.run(
                check_foreign_keys(Path(temporary_directory) / "foreign-keys.db")
            )

    def test_session_dependency_closes_session(self):
        async def check_dependency(database_path: Path) -> None:
            test_engine = create_async_engine(database._database_url(database_path))
            closed_sessions = []

            class TrackingSession(AsyncSession):
                async def close(self) -> None:
                    closed_sessions.append(self)
                    await super().close()

            test_factory = async_sessionmaker(
                bind=test_engine,
                class_=TrackingSession,
                expire_on_commit=False,
            )
            try:
                with patch.object(database, "AsyncSessionLocal", test_factory):
                    dependency = database.get_db()
                    yielded_session = await anext(dependency)
                    self.assertIsInstance(yielded_session, TrackingSession)
                    await dependency.aclose()

                self.assertEqual(closed_sessions, [yielded_session])
            finally:
                await test_engine.dispose()

        with tempfile.TemporaryDirectory() as temporary_directory:
            asyncio.run(check_dependency(Path(temporary_directory) / "session.db"))


if __name__ == "__main__":
    unittest.main()
