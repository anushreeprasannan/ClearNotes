import tempfile
import unittest
import uuid
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import String, Uuid, inspect, select
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.types import UTCDateTime
from app.models import GuestSession, User


class GuestSessionModelTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self._temporary_directory.name) / "guest-session.db"
        self.database_path = database_path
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
        table = GuestSession.__table__
        columns = table.columns
        self.assertEqual(GuestSession.__tablename__, "guest_sessions")
        self.assertIsInstance(columns["id"].type, Uuid)
        self.assertTrue(columns["id"].type.as_uuid)
        self.assertTrue(columns["id"].primary_key)
        self.assertFalse(columns["id"].nullable)
        self.assertIsInstance(columns["token_hash"].type, String)
        self.assertEqual(columns["token_hash"].type.length, 64)
        self.assertFalse(columns["token_hash"].nullable)
        self.assertIsInstance(columns["created_at"].type, UTCDateTime)
        self.assertIsInstance(columns["expires_at"].type, UTCDateTime)
        self.assertIsInstance(columns["claimed_at"].type, UTCDateTime)
        self.assertFalse(columns["created_at"].nullable)
        self.assertFalse(columns["expires_at"].nullable)
        self.assertTrue(columns["claimed_at"].nullable)
        self.assertTrue(columns["claimed_by_user_id"].nullable)
        self.assertIsInstance(columns["claimed_by_user_id"].type, Uuid)
        self.assertEqual(
            [(fk.target_fullname) for fk in columns["claimed_by_user_id"].foreign_keys],
            ["users.id"],
        )
        self.assertIsNone(columns["expires_at"].default)
        self.assertEqual(
            [column.name for column in table.primary_key.columns], ["id"]
        )

        unique_constraints = [
            constraint
            for constraint in table.constraints
            if constraint.__class__.__name__ == "UniqueConstraint"
        ]
        self.assertEqual(
            [tuple(constraint.columns.keys()) for constraint in unique_constraints],
            [("token_hash",)],
        )
        check_names = {constraint.name for constraint in table.constraints
                       if constraint.__class__.__name__ == "CheckConstraint"}
        self.assertIn("ck_guest_sessions_claim_fields_match", check_names)
        self.assertIn("ck_guest_sessions_token_hash_length_64", check_names)

    async def test_temporary_database_contains_registered_tables(self):
        self.assertTrue(self.database_path.is_file())
        async with self.engine.connect() as connection:
            table_names = await connection.run_sync(
                lambda sync_connection: inspect(sync_connection).get_table_names()
            )
        self.assertEqual(
            set(table_names),
            {"users", "auth_sessions", "guest_sessions", "papers", "paper_pages"},
        )

    async def test_uuid_timestamps_and_expiration_round_trip(self):
        timestamp = datetime(
            2025, 4, 3, 12, 30, tzinfo=timezone(timedelta(hours=5, minutes=30))
        )
        expected_utc = timestamp.astimezone(UTC)
        expiry = datetime(2025, 4, 10, 8, 0, tzinfo=UTC)
        async with self.session_factory() as session:
            guest = GuestSession(
                token_hash="a" * 64, created_at=timestamp, expires_at=expiry
            )
            session.add(guest)
            await session.commit()
            guest_id = guest.id
            session.expire_all()
            loaded = await session.scalar(
                select(GuestSession).where(GuestSession.id == guest_id)
            )
        self.assertIsInstance(guest_id, uuid.UUID)
        self.assertEqual(loaded.id, guest_id)
        self.assertEqual(loaded.created_at, expected_utc)
        self.assertEqual(loaded.created_at.tzinfo, UTC)
        self.assertEqual(loaded.expires_at, expiry)
        self.assertEqual(loaded.expires_at.tzinfo, UTC)

    async def test_naive_timestamp_is_rejected(self):
        async with self.session_factory() as session:
            session.add(
                GuestSession(
                    token_hash="b" * 64,
                    expires_at=datetime(2025, 1, 2, tzinfo=UTC),
                    created_at=datetime(2025, 1, 1),
                )
            )
            with self.assertRaises(StatementError) as raised:
                await session.flush()
        self.assertIsInstance(raised.exception.orig, ValueError)

    async def test_claim_pair_constraint_accepts_unclaimed_and_claimed(self):
        async with self.session_factory() as session:
            user = User(email="claim@example.com", password_hash="hash")
            session.add(user)
            await session.flush()
            session.add_all(
                [
                    GuestSession(token_hash="c" * 64, expires_at=datetime.now(UTC)),
                    GuestSession(
                        token_hash="d" * 64,
                        expires_at=datetime.now(UTC),
                        claimed_by_user_id=user.id,
                        claimed_at=datetime.now(UTC),
                    ),
                ]
            )
            await session.commit()

    async def test_claim_pair_constraint_rejects_only_one_claim_field(self):
        async with self.session_factory() as session:
            user = User(email="partial-claim@example.com", password_hash="hash")
            session.add(user)
            await session.flush()
            session.add(
                GuestSession(
                    token_hash="e" * 64,
                    expires_at=datetime.now(UTC),
                    claimed_by_user_id=user.id,
                )
            )
            with self.assertRaises(IntegrityError):
                await session.flush()

    async def test_token_hash_length_and_uniqueness_constraints(self):
        async with self.session_factory() as session:
            session.add(
                GuestSession(token_hash="f" * 64, expires_at=datetime.now(UTC))
            )
            await session.commit()
            session.add(
                GuestSession(token_hash="f" * 64, expires_at=datetime.now(UTC))
            )
            with self.assertRaises(IntegrityError):
                await session.flush()
            await session.rollback()
            session.add(
                GuestSession(token_hash="short", expires_at=datetime.now(UTC))
            )
            with self.assertRaises(IntegrityError):
                await session.flush()

    async def test_expiration_index_exists(self):
        async with self.engine.connect() as connection:
            indexes = await connection.run_sync(
                lambda sync_connection: inspect(sync_connection).get_indexes(
                    "guest_sessions"
                )
            )
        expires_indexes = [index for index in indexes if index["column_names"] == ["expires_at"]]
        self.assertEqual(len(expires_indexes), 1)


if __name__ == "__main__":
    unittest.main()
