import hashlib
import tempfile
import unittest
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

from sqlalchemy import event, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.types import utc_now
from app.guest_sessions import (
    DEFAULT_GUEST_SESSION_LIFETIME,
    create_guest_session,
    generate_guest_token,
    get_valid_guest_session,
    hash_guest_token,
)
from app.models import GuestSession, User


class GuestSessionServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "guest-service.db"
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
        self.session_factory = async_sessionmaker(
            self.engine, expire_on_commit=False
        )

    async def asyncTearDown(self):
        await self.engine.dispose()
        self.temporary_directory.cleanup()

    def test_generate_guest_token_is_urlsafe_and_expected_length(self):
        token = generate_guest_token()

        self.assertRegex(token, r"\A[A-Za-z0-9_-]{43}\Z")
        self.assertEqual(len(token), 43)

    def test_hash_guest_token_matches_sha256_and_is_consistent(self):
        token = generate_guest_token()

        first_hash = hash_guest_token(token)
        second_hash = hash_guest_token(token)

        self.assertEqual(first_hash, hashlib.sha256(token.encode()).hexdigest())
        self.assertEqual(first_hash, second_hash)
        self.assertRegex(first_hash, r"\A[0-9a-f]{64}\Z")

    async def test_create_guest_session_stores_hash_only_and_expires_in_30_days(self):
        fixed_now = datetime(2026, 2, 3, 4, 5, tzinfo=UTC)
        async with self.session_factory() as db:
            with patch("app.guest_sessions.utc_now", return_value=fixed_now):
                guest_session, raw_token = await create_guest_session(db)
            await db.commit()

            stored_hash = await db.scalar(
                select(GuestSession.token_hash).where(
                    GuestSession.id == guest_session.id
                )
            )

        self.assertEqual(DEFAULT_GUEST_SESSION_LIFETIME, timedelta(days=30))
        self.assertEqual(guest_session.expires_at, fixed_now + timedelta(days=30))
        self.assertEqual(stored_hash, hash_guest_token(raw_token))
        self.assertNotEqual(stored_hash, raw_token)
        self.assertNotIn(raw_token, stored_hash)
        self.assertEqual(guest_session.created_at, fixed_now)
        self.assertEqual(guest_session.created_at.tzinfo, UTC)
        self.assertEqual(guest_session.expires_at.tzinfo, UTC)

    async def test_lookup_with_raw_token_returns_valid_session(self):
        async with self.session_factory() as db:
            guest_session, raw_token = await create_guest_session(db)
            await db.commit()

            found = await get_valid_guest_session(db, raw_token)

        self.assertIsNotNone(found)
        self.assertEqual(found.id, guest_session.id)

    async def test_unknown_token_returns_none(self):
        async with self.session_factory() as db:
            found = await get_valid_guest_session(db, generate_guest_token())

        self.assertIsNone(found)

    async def test_empty_and_malformed_tokens_are_rejected_before_query(self):
        invalid_tokens = ("", "not a guest token", "short", None, 123)
        async with self.session_factory() as db:
            for token in invalid_tokens:
                with self.subTest(token=token):
                    with self.assertRaises(ValueError):
                        await get_valid_guest_session(db, token)

    async def test_expired_session_is_not_returned(self):
        expired_token = generate_guest_token()
        async with self.session_factory() as db:
            db.add(
                GuestSession(
                    token_hash=hash_guest_token(expired_token),
                    created_at=utc_now() - timedelta(days=31),
                    expires_at=utc_now() - timedelta(seconds=1),
                )
            )
            await db.commit()

            found = await get_valid_guest_session(db, expired_token)

        self.assertIsNone(found)

    async def test_claimed_session_is_not_returned(self):
        claimed_token = generate_guest_token()
        async with self.session_factory() as db:
            user = User(email="claimed@example.com", password_hash="hash")
            db.add(user)
            await db.flush()
            db.add(
                GuestSession(
                    token_hash=hash_guest_token(claimed_token),
                    expires_at=utc_now() + timedelta(days=1),
                    claimed_by_user_id=user.id,
                    claimed_at=utc_now(),
                )
            )
            await db.commit()

            found = await get_valid_guest_session(db, claimed_token)

        self.assertIsNone(found)

    async def test_either_claim_field_set_makes_session_invalid(self):
        token = generate_guest_token()
        for claimed_by_user_id, claimed_at in (
            (uuid.uuid4(), None),
            (None, utc_now()),
        ):
            with self.subTest(
                claimed_by_user_id=claimed_by_user_id, claimed_at=claimed_at
            ):
                guest_session = GuestSession(
                    token_hash=hash_guest_token(token),
                    expires_at=utc_now() + timedelta(days=1),
                    claimed_by_user_id=claimed_by_user_id,
                    claimed_at=claimed_at,
                )
                mock_db = type("MockSession", (), {})()
                mock_db.scalar = AsyncMock(return_value=guest_session)

                found = await get_valid_guest_session(mock_db, token)

                self.assertIsNone(found)

    async def test_timestamp_round_trip_is_utc_aware(self):
        token = generate_guest_token()
        async with self.session_factory() as db:
            guest_session, _ = await create_guest_session(db)
            session_id = guest_session.id
            guest_session.token_hash = hash_guest_token(token)
            await db.commit()
            db.expire_all()
            loaded = await db.scalar(
                select(GuestSession).where(GuestSession.id == session_id)
            )

        self.assertEqual(loaded.created_at.tzinfo, UTC)
        self.assertEqual(loaded.expires_at.tzinfo, UTC)
        self.assertGreater(loaded.expires_at, loaded.created_at)

    async def test_invalid_lifetime_is_rejected_without_adding_record(self):
        invalid_lifetimes = (timedelta(0), timedelta(seconds=-1), 30, None)
        async with self.session_factory() as db:
            for lifetime in invalid_lifetimes:
                with self.subTest(lifetime=lifetime):
                    with self.assertRaises(ValueError):
                        await create_guest_session(db, lifetime=lifetime)
            count = await db.scalar(select(GuestSession.id))

        self.assertIsNone(count)

    async def test_custom_positive_lifetime_is_supported(self):
        lifetime = timedelta(days=7)
        async with self.session_factory() as db:
            guest_session, _ = await create_guest_session(db, lifetime=lifetime)

        self.assertEqual(guest_session.expires_at - guest_session.created_at, lifetime)

    async def test_create_guest_session_does_not_commit_its_transaction(self):
        async with self.session_factory() as db:
            guest_session, _ = await create_guest_session(db)
            guest_session_id = guest_session.id
            await db.rollback()

        async with self.session_factory() as fresh_db:
            persisted_session = await fresh_db.scalar(
                select(GuestSession).where(GuestSession.id == guest_session_id)
            )

        self.assertIsNone(persisted_session)


if __name__ == "__main__":
    unittest.main()
