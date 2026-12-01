import uuid
from datetime import UTC, datetime, timedelta, timezone
import tempfile
import unittest
from pathlib import Path

from sqlalchemy import String, Uuid, select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.models.user import UTCDateTime, User


class UserModelTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self._temporary_directory.name) / "user-model.db"
        self.engine = create_async_engine(
            f"sqlite+aiosqlite:///{database_path.as_posix()}"
        )
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.session_factory = async_sessionmaker(self.engine, expire_on_commit=False)

    async def asyncTearDown(self):
        await self.engine.dispose()
        self._temporary_directory.cleanup()

    def test_table_and_column_definitions(self):
        self.assertEqual(User.__tablename__, "users")
        columns = User.__table__.columns

        self.assertIsInstance(columns["id"].type, Uuid)
        self.assertTrue(columns["id"].type.as_uuid)
        self.assertIsInstance(columns["email"].type, String)
        self.assertEqual(columns["email"].type.length, 320)
        self.assertIsInstance(columns["display_name"].type, String)
        self.assertEqual(columns["display_name"].type.length, 100)
        self.assertIsInstance(columns["password_hash"].type, String)
        self.assertEqual(columns["password_hash"].type.length, 512)
        self.assertIsInstance(columns["created_at"].type, UTCDateTime)
        self.assertIsInstance(columns["updated_at"].type, UTCDateTime)

        self.assertTrue(columns["id"].primary_key)
        self.assertFalse(columns["email"].nullable)
        self.assertTrue(columns["email"].unique)
        self.assertTrue(columns["display_name"].nullable)
        self.assertFalse(columns["password_hash"].nullable)
        self.assertFalse(columns["created_at"].nullable)
        self.assertFalse(columns["updated_at"].nullable)

        unique_columns = {
            tuple(constraint.columns.keys())
            for constraint in User.__table__.constraints
            if constraint.__class__.__name__ == "UniqueConstraint"
        }
        self.assertIn(("email",), unique_columns)
        self.assertEqual(
            [column.name for column in User.__table__.primary_key.columns],
            ["id"],
        )

    async def test_uuid_and_utc_timestamps_round_trip(self):
        non_utc_timestamp = datetime(
            2025, 4, 3, 12, 30, tzinfo=timezone(timedelta(hours=5, minutes=30))
        )
        expected_utc = non_utc_timestamp.astimezone(UTC)

        async with self.session_factory() as session:
            user = User(
                email="reader@example.com",
                password_hash="encoded-hash",
                created_at=non_utc_timestamp,
                updated_at=non_utc_timestamp,
            )
            session.add(user)
            await session.commit()
            user_id = user.id
            session.expire_all()

            loaded = await session.scalar(select(User).where(User.id == user_id))

        self.assertIsNotNone(loaded)
        self.assertIsInstance(user_id, uuid.UUID)
        self.assertEqual(loaded.id, user_id)
        self.assertEqual(loaded.created_at, expected_utc)
        self.assertEqual(loaded.updated_at, expected_utc)
        self.assertEqual(loaded.created_at.tzinfo, UTC)
        self.assertEqual(loaded.updated_at.tzinfo, UTC)

    async def test_naive_datetime_is_rejected(self):
        async with self.session_factory() as session:
            session.add(
                User(
                    email="naive@example.com",
                    password_hash="encoded-hash",
                    created_at=datetime(2025, 1, 1),
                )
            )
            with self.assertRaises(StatementError) as raised:
                await session.flush()

        self.assertIsInstance(raised.exception.orig, ValueError)

    async def test_duplicate_email_violates_unique_constraint(self):
        async with self.session_factory() as session:
            session.add_all(
                [
                    User(email="duplicate@example.com", password_hash="hash-one"),
                    User(email="duplicate@example.com", password_hash="hash-two"),
                ]
            )
            with self.assertRaises(IntegrityError):
                await session.flush()

    async def test_updated_at_changes_on_orm_update(self):
        old_timestamp = datetime(2000, 1, 1, tzinfo=UTC)
        async with self.session_factory() as session:
            user = User(
                email="update@example.com",
                password_hash="encoded-hash",
                updated_at=old_timestamp,
            )
            session.add(user)
            await session.commit()

            user.display_name = "Updated name"
            await session.commit()
            await session.refresh(user)

            self.assertGreater(user.updated_at, old_timestamp)
            self.assertEqual(user.updated_at.tzinfo, UTC)


if __name__ == "__main__":
    unittest.main()
