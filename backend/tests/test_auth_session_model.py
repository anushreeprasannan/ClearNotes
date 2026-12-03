import tempfile
import unittest
import uuid
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import String, Uuid, event, select, text
from sqlalchemy.exc import IntegrityError, StatementError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from app.db.base import Base
from app.db.types import UTCDateTime
from app.models import AuthSession, User


class AuthSessionModelTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self._temporary_directory.name) / "auth-session-model.db"
        self.engine = create_async_engine(
            f"sqlite+aiosqlite:///{database_path.as_posix()}"
        )

        @event.listens_for(self.engine.sync_engine, "connect")
        def enable_sqlite_foreign_keys(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute("PRAGMA foreign_keys=ON")
            finally:
                cursor.close()

        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        self.session_factory = async_sessionmaker(self.engine, expire_on_commit=False)

    async def asyncTearDown(self):
        await self.engine.dispose()
        self._temporary_directory.cleanup()

    async def _add_user(self, session, email=None):
        user = User(
            email=email or f"{uuid.uuid4()}@example.com", password_hash="hash"
        )
        session.add(user)
        await session.flush()
        return user

    def _auth_session(self, user_id, token_hash="a" * 64, **values):
        session_values = {
            "user_id": user_id,
            "token_hash": token_hash,
            "expires_at": datetime.now(UTC) + timedelta(days=1),
        }
        session_values.update(values)
        return AuthSession(**session_values)

    def test_table_columns_constraints_foreign_key_and_index(self):
        table = AuthSession.__table__
        columns = table.columns
        self.assertEqual(AuthSession.__tablename__, "auth_sessions")
        self.assertIsInstance(columns["id"].type, Uuid)
        self.assertTrue(columns["id"].type.as_uuid)
        self.assertTrue(columns["id"].primary_key)
        self.assertFalse(columns["id"].nullable)
        self.assertIsInstance(columns["user_id"].type, Uuid)
        self.assertIsInstance(columns["token_hash"].type, String)
        self.assertEqual(columns["token_hash"].type.length, 64)
        self.assertIsInstance(columns["created_at"].type, UTCDateTime)
        self.assertIsInstance(columns["expires_at"].type, UTCDateTime)
        self.assertIsInstance(columns["revoked_at"].type, UTCDateTime)
        for name in ("user_id", "token_hash", "created_at", "expires_at"):
            self.assertFalse(columns[name].nullable, name)
        self.assertTrue(columns["revoked_at"].nullable)
        self.assertEqual(columns["created_at"].default.arg.__name__, "utc_now")
        self.assertIsNone(columns["expires_at"].default)
        self.assertTrue(columns["token_hash"].unique)

        foreign_key = next(iter(columns["user_id"].foreign_keys))
        self.assertEqual(foreign_key.target_fullname, "users.id")
        self.assertEqual(foreign_key.ondelete, "CASCADE")
        self.assertEqual(
            {tuple(index.columns.keys()) for index in table.indexes}, {("user_id",)}
        )
        check_names = {
            constraint.name
            for constraint in table.constraints
            if constraint.__class__.__name__ == "CheckConstraint"
        }
        self.assertEqual(
            check_names,
            {
                "ck_auth_sessions_token_hash_sha256_hex",
                "ck_auth_sessions_expires_after_created",
            },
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
        self.assertEqual(unique_constraints[0].name, "uq_auth_sessions_token_hash")

    async def test_sqlite_foreign_keys_are_enabled(self):
        async with self.engine.connect() as connection:
            result = await connection.execute(text("PRAGMA foreign_keys"))
        self.assertEqual(result.scalar_one(), 1)

    async def test_valid_lowercase_sha256_hex_hash_is_accepted(self):
        token_hash = "0123456789abcdef" * 4
        async with self.session_factory() as session:
            user = await self._add_user(session)
            auth_session = self._auth_session(user.id, token_hash=token_hash)
            session.add(auth_session)
            await session.commit()
            self.assertIsInstance(auth_session.id, uuid.UUID)

    async def test_invalid_token_hashes_are_rejected(self):
        invalid_hashes = (
            "a" * 63,
            "A" + "a" * 63,
            "g" + "a" * 63,
        )
        for token_hash in invalid_hashes:
            async with self.session_factory() as session:
                user = await self._add_user(session)
                session.add(self._auth_session(user.id, token_hash=token_hash))
                with self.assertRaises(IntegrityError):
                    await session.flush()

    async def test_duplicate_token_hash_is_rejected(self):
        token_hash = "b" * 64
        async with self.session_factory() as session:
            user = await self._add_user(session)
            session.add_all(
                [
                    self._auth_session(user.id, token_hash=token_hash),
                    self._auth_session(user.id, token_hash=token_hash),
                ]
            )
            with self.assertRaises(IntegrityError):
                await session.flush()

    async def test_missing_user_is_rejected_by_foreign_key(self):
        async with self.session_factory() as session:
            session.add(self._auth_session(uuid.uuid4()))
            with self.assertRaises(IntegrityError):
                await session.flush()

    async def test_utc_timestamps_round_trip(self):
        created_at = datetime(
            2025, 4, 3, 12, 30, tzinfo=timezone(timedelta(hours=5, minutes=30))
        )
        expires_at = datetime(
            2025, 5, 3, 12, 30, tzinfo=timezone(timedelta(hours=5, minutes=30))
        )
        async with self.session_factory() as session:
            user = await self._add_user(session)
            auth_session = self._auth_session(
                user.id,
                token_hash="c" * 64,
                created_at=created_at,
                expires_at=expires_at,
            )
            session.add(auth_session)
            await session.commit()
            session_id = auth_session.id
            session.expire_all()
            loaded = await session.scalar(
                select(AuthSession).where(AuthSession.id == session_id)
            )
        self.assertEqual(loaded.created_at, created_at.astimezone(UTC))
        self.assertEqual(loaded.expires_at, expires_at.astimezone(UTC))
        self.assertEqual(loaded.created_at.tzinfo, UTC)
        self.assertEqual(loaded.expires_at.tzinfo, UTC)

    async def test_naive_timestamps_are_rejected(self):
        for timestamp_field in ("created_at", "expires_at"):
            async with self.session_factory() as session:
                user = await self._add_user(session)
                values = {timestamp_field: datetime(2025, 1, 1)}
                if timestamp_field == "created_at":
                    values["expires_at"] = datetime(2025, 1, 2, tzinfo=UTC)
                else:
                    values["created_at"] = datetime(2025, 1, 1, tzinfo=UTC)
                    values["expires_at"] = datetime(2025, 1, 2)
                session.add(self._auth_session(user.id, **values))
                with self.assertRaises(StatementError) as raised:
                    await session.flush()
                self.assertIsInstance(raised.exception.orig, ValueError)

    async def test_expires_at_must_be_after_created_at(self):
        timestamp = datetime(2025, 1, 2, tzinfo=UTC)
        async with self.session_factory() as session:
            user = await self._add_user(session)
            session.add(
                self._auth_session(
                    user.id,
                    created_at=timestamp,
                    expires_at=timestamp - timedelta(seconds=1),
                )
            )
            with self.assertRaises(IntegrityError):
                await session.flush()

    async def test_revoked_at_can_be_null_or_populated(self):
        revoked_at = datetime(2025, 1, 1, tzinfo=UTC)
        async with self.session_factory() as session:
            user = await self._add_user(session)
            active = self._auth_session(user.id, token_hash="d" * 64)
            revoked = self._auth_session(
                user.id, token_hash="e" * 64, revoked_at=revoked_at
            )
            session.add_all([active, revoked])
            await session.commit()
            await session.refresh(revoked)
        self.assertIsNone(active.revoked_at)
        self.assertEqual(revoked.revoked_at, revoked_at)
        self.assertEqual(revoked.revoked_at.tzinfo, UTC)

    async def test_bidirectional_user_relationships(self):
        async with self.session_factory() as session:
            user = await self._add_user(session)
            auth_session = self._auth_session(user.id)
            session.add(auth_session)
            await session.commit()
            user_id = user.id
            session_id = auth_session.id

            loaded_user = await session.scalar(
                select(User)
                .where(User.id == user_id)
                .options(selectinload(User.auth_sessions))
            )
            loaded_auth_session = await session.scalar(
                select(AuthSession)
                .where(AuthSession.id == session_id)
                .options(selectinload(AuthSession.user))
            )
        self.assertEqual([item.id for item in loaded_user.auth_sessions], [session_id])
        self.assertEqual(loaded_auth_session.user.id, user_id)

    async def test_user_deletion_cascades_to_auth_sessions(self):
        async with self.session_factory() as session:
            user = await self._add_user(session)
            auth_session = self._auth_session(user.id)
            session.add(auth_session)
            await session.commit()
            user_id = user.id
            session_id = auth_session.id
            await session.delete(user)
            await session.commit()
            remaining = await session.scalar(
                select(AuthSession.id).where(AuthSession.id == session_id)
            )
        self.assertIsNone(remaining)


if __name__ == "__main__":
    unittest.main()
