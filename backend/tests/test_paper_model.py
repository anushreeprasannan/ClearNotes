import tempfile
import unittest
import uuid
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import (
    BigInteger,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
    event,
    inspect,
    select,
    text,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.types import UTCDateTime
from app.models import GuestSession, Paper, User


class PaperModelTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self._temporary_directory.name) / "paper-model.db"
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

    async def _add_user(self, session, email="owner@example.com"):
        user = User(email=email, password_hash="hash")
        session.add(user)
        await session.flush()
        return user

    async def _add_guest(self, session, token="a" * 64):
        guest = GuestSession(token_hash=token, expires_at=datetime.now(UTC))
        session.add(guest)
        await session.flush()
        return guest

    def _paper(self, storage_key="papers/example.pdf", **kwargs):
        values = {
            "original_filename": "example.pdf",
            "storage_key": storage_key,
            "file_size_bytes": 1024,
            "mime_type": "application/pdf",
        }
        values.update(kwargs)
        return Paper(**values)

    def test_table_columns_constraints_and_indexes(self):
        table = Paper.__table__
        columns = table.columns
        self.assertEqual(Paper.__tablename__, "papers")
        self.assertIsInstance(columns["id"].type, Uuid)
        self.assertTrue(columns["id"].type.as_uuid)
        self.assertTrue(columns["id"].primary_key)
        self.assertFalse(columns["id"].nullable)

        expected_types = {
            "original_filename": (String, 255),
            "storage_key": (String, 512),
            "extracted_title": (String, 500),
            "mime_type": (String, 127),
            "processing_status": (String, 32),
        }
        for name, (type_class, length) in expected_types.items():
            self.assertIsInstance(columns[name].type, type_class)
            self.assertEqual(columns[name].type.length, length)
        self.assertIsInstance(columns["file_size_bytes"].type, BigInteger)
        self.assertIsInstance(columns["page_count"].type, Integer)
        self.assertIsInstance(columns["research_structure_json"].type, JSON)
        self.assertIsInstance(columns["processing_error"].type, Text)
        self.assertIsInstance(columns["created_at"].type, UTCDateTime)
        self.assertIsInstance(columns["updated_at"].type, UTCDateTime)

        for name in (
            "original_filename", "storage_key", "file_size_bytes", "mime_type",
            "processing_status", "created_at", "updated_at",
        ):
            self.assertFalse(columns[name].nullable, name)
        for name in (
            "user_id", "guest_session_id", "extracted_title",
            "research_structure_json", "page_count", "processing_error",
        ):
            self.assertTrue(columns[name].nullable, name)

        self.assertEqual(columns["processing_status"].default.arg, "pending")
        self.assertEqual(columns["created_at"].default.arg.__name__, "utc_now")
        self.assertEqual(columns["updated_at"].default.arg.__name__, "utc_now")
        self.assertEqual(columns["updated_at"].onupdate.arg.__name__, "utc_now")
        self.assertTrue(columns["storage_key"].unique)
        self.assertEqual(
            [(fk.target_fullname, fk.ondelete) for fk in columns["user_id"].foreign_keys],
            [("users.id", "CASCADE")],
        )
        self.assertEqual(
            [(fk.target_fullname, fk.ondelete) for fk in columns["guest_session_id"].foreign_keys],
            [("guest_sessions.id", "CASCADE")],
        )

        check_names = {
            constraint.name
            for constraint in table.constraints
            if constraint.__class__.__name__ == "CheckConstraint"
        }
        self.assertEqual(
            check_names,
            {
                "ck_papers_exactly_one_owner",
                "ck_papers_positive_file_size",
                "ck_papers_positive_page_count",
                "ck_papers_valid_processing_status",
            },
        )
        indexes = {tuple(index.columns.keys()) for index in table.indexes}
        self.assertEqual(indexes, {("user_id",), ("guest_session_id",)})

    async def test_sqlite_foreign_keys_are_enabled(self):
        async with self.engine.connect() as connection:
            result = await connection.execute(text("PRAGMA foreign_keys"))
        self.assertEqual(result.scalar_one(), 1)

    async def test_temporary_database_contains_registered_tables(self):
        async with self.engine.connect() as connection:
            table_names = await connection.run_sync(
                lambda sync_connection: inspect(sync_connection).get_table_names()
            )
        self.assertEqual(
            set(table_names),
            {"users", "auth_sessions", "guest_sessions", "papers", "paper_pages"},
        )

    async def test_uuid_and_utc_timestamps_round_trip(self):
        timestamp = datetime(
            2025, 4, 3, 12, 30, tzinfo=timezone(timedelta(hours=5, minutes=30))
        )
        expected_utc = timestamp.astimezone(UTC)
        async with self.session_factory() as session:
            user = await self._add_user(session)
            paper = self._paper(
                user_id=user.id, created_at=timestamp, updated_at=timestamp
            )
            session.add(paper)
            await session.commit()
            paper_id = paper.id
            session.expire_all()
            loaded = await session.scalar(select(Paper).where(Paper.id == paper_id))
        self.assertIsInstance(paper_id, uuid.UUID)
        self.assertEqual(loaded.created_at, expected_utc)
        self.assertEqual(loaded.updated_at, expected_utc)
        self.assertEqual(loaded.created_at.tzinfo, UTC)
        self.assertEqual(loaded.updated_at.tzinfo, UTC)

    async def test_owner_constraint_accepts_user_or_guest(self):
        async with self.session_factory() as session:
            user = await self._add_user(session)
            guest = await self._add_guest(session)
            session.add_all(
                [
                    self._paper("papers/user.pdf", user_id=user.id),
                    self._paper("papers/guest.pdf", guest_session_id=guest.id),
                ]
            )
            await session.commit()

    async def test_owner_constraint_rejects_both_or_neither(self):
        async with self.session_factory() as session:
            user = await self._add_user(session)
            guest = await self._add_guest(session)
            session.add(
                self._paper(
                    "papers/both.pdf", user_id=user.id, guest_session_id=guest.id
                )
            )
            with self.assertRaises(IntegrityError):
                await session.flush()
            await session.rollback()

        async with self.session_factory() as session:
            session.add(self._paper("papers/neither.pdf"))
            with self.assertRaises(IntegrityError):
                await session.flush()

    async def test_foreign_keys_reject_missing_owners(self):
        async with self.session_factory() as session:
            session.add(
                self._paper("papers/missing-user.pdf", user_id=uuid.uuid4())
            )
            with self.assertRaises(IntegrityError):
                await session.flush()
            await session.rollback()
            session.add(
                self._paper(
                    "papers/missing-guest.pdf", guest_session_id=uuid.uuid4()
                )
            )
            with self.assertRaises(IntegrityError):
                await session.flush()

    async def test_file_size_and_page_count_constraints(self):
        invalid_values = (
            ("papers/zero-size.pdf", 0, 1),
            ("papers/negative-size.pdf", -1, 1),
            ("papers/zero-pages.pdf", 1, 0),
            ("papers/negative-pages.pdf", 1, -1),
        )
        for index, (key, size, pages) in enumerate(invalid_values):
            async with self.session_factory() as session:
                user = await self._add_user(session, f"size-{index}@example.com")
                session.add(
                    self._paper(
                        key,
                        user_id=user.id,
                        file_size_bytes=size,
                        page_count=pages,
                    )
                )
                with self.assertRaises(IntegrityError):
                    await session.flush()

        async with self.session_factory() as session:
            user = await self._add_user(session, "null-pages@example.com")
            session.add(
                self._paper("papers/null-pages.pdf", user_id=user.id, page_count=None)
            )
            await session.commit()

    async def test_processing_status_constraint(self):
        valid_statuses = ("pending", "processing", "completed", "failed")
        async with self.session_factory() as session:
            user = await self._add_user(session)
            session.add_all(
                [
                    self._paper(f"papers/{status}.pdf", user_id=user.id,
                                processing_status=status)
                    for status in valid_statuses
                ]
            )
            await session.commit()
            session.add(
                self._paper(
                    "papers/invalid.pdf", user_id=user.id, processing_status="unknown"
                )
            )
            with self.assertRaises(IntegrityError):
                await session.flush()

    async def test_json_structure_round_trip(self):
        structure = {
            "page_count": 2,
            "title": {"text": "A research paper", "status": "uncertain"},
            "sections": {"abstract": {"status": "detected", "occurrences": []}},
        }
        async with self.session_factory() as session:
            user = await self._add_user(session)
            paper = self._paper(user_id=user.id, research_structure_json=structure)
            session.add(paper)
            await session.commit()
            paper_id = paper.id
            session.expire_all()
            loaded = await session.scalar(select(Paper).where(Paper.id == paper_id))
        self.assertEqual(loaded.research_structure_json, structure)

    async def test_storage_key_is_unique(self):
        async with self.session_factory() as session:
            user = await self._add_user(session)
            session.add(self._paper(user_id=user.id))
            await session.commit()
            session.add(self._paper(user_id=user.id))
            with self.assertRaises(IntegrityError):
                await session.flush()

    async def test_updated_at_changes_on_orm_update(self):
        original = datetime(2000, 1, 1, tzinfo=UTC)
        async with self.session_factory() as session:
            user = await self._add_user(session)
            paper = self._paper(user_id=user.id, updated_at=original)
            session.add(paper)
            await session.commit()
            paper.processing_status = "processing"
            await session.commit()
            await session.refresh(paper)
        self.assertGreater(paper.updated_at, original)
        self.assertEqual(paper.updated_at.tzinfo, UTC)

    async def test_owner_deletion_cascades_to_papers(self):
        async with self.session_factory() as session:
            user = await self._add_user(session)
            user_paper = self._paper("papers/deleted-user.pdf", user_id=user.id)
            session.add(user_paper)
            await session.commit()
            await session.delete(user)
            await session.commit()
            self.assertIsNone(
                await session.scalar(select(Paper.id).where(Paper.id == user_paper.id))
            )

            guest = await self._add_guest(session)
            guest_paper = self._paper(
                "papers/deleted-guest.pdf", guest_session_id=guest.id
            )
            session.add(guest_paper)
            await session.commit()
            await session.delete(guest)
            await session.commit()
            self.assertIsNone(
                await session.scalar(select(Paper.id).where(Paper.id == guest_paper.id))
            )


if __name__ == "__main__":
    unittest.main()
