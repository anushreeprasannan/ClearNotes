import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from http.cookies import SimpleCookie
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException, Response
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import (
    ENVIRONMENT_VARIABLE,
    GUEST_SESSION_COOKIE_NAME,
    Settings,
    get_settings,
)
from app.db.base import Base
from app.db.types import utc_now
from app.guest_session_dependencies import get_current_guest_session
from app.guest_sessions import (
    create_guest_session,
    generate_guest_token,
    hash_guest_token,
)
from app.main import app, bootstrap_guest_session
from app.models import GuestSession, User


class GuestSessionConfigurationTests(unittest.TestCase):
    def test_development_is_the_default_and_cookie_is_not_secure(self):
        settings = get_settings({})

        self.assertEqual(settings.environment, "development")
        self.assertFalse(settings.guest_cookie_secure)

    def test_production_cookie_is_secure(self):
        settings = get_settings({ENVIRONMENT_VARIABLE: "production"})

        self.assertEqual(settings.environment, "production")
        self.assertTrue(settings.guest_cookie_secure)

    def test_development_cookie_is_not_secure(self):
        settings = get_settings({ENVIRONMENT_VARIABLE: "development"})

        self.assertFalse(settings.guest_cookie_secure)

    def test_unsupported_environment_is_rejected(self):
        with self.assertRaises(ValueError):
            get_settings({ENVIRONMENT_VARIABLE: "staging"})


class GuestSessionDatabaseMixin:
    async def asyncSetUp(self):
        self.temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self.temporary_directory.name) / "guest-session-api.db"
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

    def _cookie(self, response: Response):
        cookie_header = response.headers.get("set-cookie")
        self.assertIsNotNone(cookie_header)
        parsed = SimpleCookie()
        parsed.load(cookie_header)
        return parsed[GUEST_SESSION_COOKIE_NAME]

    async def _session_count(self, db: AsyncSession) -> int:
        return await db.scalar(select(func.count()).select_from(GuestSession))


class GuestSessionApiTests(GuestSessionDatabaseMixin, unittest.IsolatedAsyncioTestCase):
    async def test_bootstrap_creates_session_sets_cookie_and_returns_no_secret(self):
        response = Response()
        async with self.session_factory() as db:
            body = await bootstrap_guest_session(response=response, db=db)

            self.assertEqual(await self._session_count(db), 1)
            parsed_cookie = self._cookie(response)
            guest_session = await db.scalar(
                select(GuestSession).where(
                    GuestSession.token_hash == hash_guest_token(parsed_cookie.value)
                )
            )

        self.assertEqual(body["status"], "active")
        self.assertEqual(body["expires_at"], guest_session.expires_at.isoformat())
        self.assertNotIn(parsed_cookie.value, str(body))
        self.assertNotIn(guest_session.token_hash, str(body))
        self.assertEqual(parsed_cookie["httponly"], True)
        self.assertEqual(parsed_cookie["secure"], "")
        self.assertEqual(parsed_cookie["samesite"], "lax")
        self.assertEqual(parsed_cookie["path"], "/")
        cookie_expiry = parsedate_to_datetime(parsed_cookie["expires"])
        self.assertEqual(cookie_expiry, guest_session.expires_at.replace(microsecond=0))

    async def test_valid_cookie_reuses_session_without_new_cookie_or_record(self):
        async with self.session_factory() as db:
            existing, raw_token = await create_guest_session(db)
            await db.commit()
            existing_id = existing.id

            response = Response()
            body = await bootstrap_guest_session(
                response=response,
                guest_token=raw_token,
                db=db,
            )

            self.assertEqual(await self._session_count(db), 1)

        self.assertNotIn("set-cookie", response.headers)
        self.assertEqual(body["expires_at"], existing.expires_at.isoformat())
        self.assertEqual(body["status"], "active")
        self.assertIsNotNone(existing_id)

    async def test_invalid_cookies_create_replacements_without_deleting_old_rows(self):
        async with self.session_factory() as db:
            expired_token = generate_guest_token()
            expired = GuestSession(
                token_hash=hash_guest_token(expired_token),
                created_at=utc_now() - timedelta(days=31),
                expires_at=utc_now() - timedelta(seconds=1),
            )
            claimed_user = User(email="claimed-api@example.com", password_hash="hash")
            db.add(claimed_user)
            await db.flush()
            claimed_token = generate_guest_token()
            claimed = GuestSession(
                token_hash=hash_guest_token(claimed_token),
                expires_at=utc_now() + timedelta(days=1),
                claimed_by_user_id=claimed_user.id,
                claimed_at=utc_now(),
            )
            db.add_all([expired, claimed])
            await db.commit()
            expired_id = expired.id
            claimed_id = claimed.id

            invalid_tokens = (
                ("malformed", "not-a-token"),
                ("unknown", generate_guest_token()),
                ("expired", expired_token),
                ("claimed", claimed_token),
            )
            expected_count = 2
            for name, token in invalid_tokens:
                with self.subTest(cookie=name):
                    response = Response()
                    body = await bootstrap_guest_session(
                        response=response,
                        guest_token=token,
                        db=db,
                    )
                    new_cookie = self._cookie(response)
                    self.assertEqual(body["status"], "active")
                    self.assertNotEqual(new_cookie.value, token)
                    expected_count += 1
                    self.assertEqual(await self._session_count(db), expected_count)

            remaining_ids = set(
                (await db.scalars(select(GuestSession.id))).all()
            )

        self.assertIn(expired_id, remaining_ids)
        self.assertIn(claimed_id, remaining_ids)

    async def test_missing_cookie_creates_session(self):
        response = Response()
        async with self.session_factory() as db:
            await bootstrap_guest_session(response=response, db=db)

            self.assertEqual(await self._session_count(db), 1)

        self._cookie(response)

    async def test_commit_failure_rolls_back_and_does_not_set_cookie(self):
        class FailingCommitSession(AsyncSession):
            async def commit(self):
                raise RuntimeError("simulated commit failure")

        failing_factory = async_sessionmaker(
            self.engine,
            class_=FailingCommitSession,
            expire_on_commit=False,
        )
        response = Response()
        async with failing_factory() as db:
            with self.assertRaises(HTTPException) as raised:
                await bootstrap_guest_session(response=response, db=db)

        self.assertEqual(raised.exception.status_code, 500)
        self.assertNotIn("set-cookie", response.headers)
        async with self.session_factory() as fresh_db:
            self.assertEqual(await self._session_count(fresh_db), 0)

    async def test_production_sets_secure_cookie(self):
        response = Response()
        with patch("app.main.settings", Settings(environment="production")):
            async with self.session_factory() as db:
                await bootstrap_guest_session(response=response, db=db)

        self.assertEqual(self._cookie(response)["secure"], True)


class GuestSessionDependencyTests(GuestSessionDatabaseMixin, unittest.IsolatedAsyncioTestCase):
    async def test_valid_cookie_returns_guest_session(self):
        async with self.session_factory() as db:
            guest_session, raw_token = await create_guest_session(db)
            await db.commit()

            found = await get_current_guest_session(guest_token=raw_token, db=db)

        self.assertEqual(found.id, guest_session.id)

    async def test_missing_malformed_and_unknown_cookies_return_401(self):
        invalid_tokens = (None, "not-a-token", generate_guest_token())
        async with self.session_factory() as db:
            for token in invalid_tokens:
                with self.subTest(token=token):
                    with self.assertRaises(HTTPException) as raised:
                        await get_current_guest_session(guest_token=token, db=db)
                    self.assertEqual(raised.exception.status_code, 401)
                    self.assertEqual(
                        raised.exception.detail, "A valid guest session is required."
                    )

    async def test_expired_and_claimed_cookies_return_401(self):
        async with self.session_factory() as db:
            expired_token = generate_guest_token()
            claimed_token = generate_guest_token()
            user = User(email="claimed-dependency@example.com", password_hash="hash")
            db.add(user)
            await db.flush()
            db.add_all(
                [
                    GuestSession(
                        token_hash=hash_guest_token(expired_token),
                        created_at=utc_now() - timedelta(days=31),
                        expires_at=utc_now() - timedelta(seconds=1),
                    ),
                    GuestSession(
                        token_hash=hash_guest_token(claimed_token),
                        expires_at=utc_now() + timedelta(days=1),
                        claimed_by_user_id=user.id,
                        claimed_at=utc_now(),
                    ),
                ]
            )
            await db.commit()

            for token in (expired_token, claimed_token):
                with self.subTest(token=token):
                    with self.assertRaises(HTTPException) as raised:
                        await get_current_guest_session(guest_token=token, db=db)
                    self.assertEqual(raised.exception.status_code, 401)


class GuestSessionCorsTests(unittest.IsolatedAsyncioTestCase):
    async def test_frontend_origin_is_allowed_with_credentials_not_wildcard(self):
        sent_messages = []

        async def receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message):
            sent_messages.append(message)

        scope = {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "OPTIONS",
            "scheme": "http",
            "path": "/api/guest-session",
            "raw_path": b"/api/guest-session",
            "query_string": b"",
            "root_path": "",
            "headers": [
                (b"origin", b"http://localhost:5173"),
                (b"access-control-request-method", b"POST"),
            ],
            "server": ("testserver", 80),
            "client": ("testclient", 12345),
        }

        await app(scope, receive, send)
        response_headers = dict(sent_messages[0]["headers"])

        self.assertEqual(
            response_headers[b"access-control-allow-origin"],
            b"http://localhost:5173",
        )
        self.assertEqual(
            response_headers[b"access-control-allow-credentials"], b"true"
        )
        self.assertNotEqual(response_headers[b"access-control-allow-origin"], b"*")


if __name__ == "__main__":
    unittest.main()
