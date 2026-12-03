import tempfile
import unittest
import uuid
from pathlib import Path

from sqlalchemy import (
    Boolean,
    Integer,
    JSON,
    Text,
    Uuid,
    event,
    inspect,
    select,
    text,
)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import selectinload

from app.db.base import Base
from app.models import Paper, PaperPage, User


class PaperPageModelTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._temporary_directory = tempfile.TemporaryDirectory()
        database_path = Path(self._temporary_directory.name) / "paper-page-model.db"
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

    async def _make_paper(self, session, storage_key="paper.pdf"):
        user = User(email=f"{uuid.uuid4()}@example.com", password_hash="hash")
        paper = Paper(
            user=user,
            original_filename="paper.pdf",
            storage_key=storage_key,
            file_size_bytes=100,
            mime_type="application/pdf",
        )
        session.add(paper)
        await session.flush()
        return paper

    def _page(self, paper_id, page_number, **values):
        page_values = {
            "paper_id": paper_id,
            "page_number": page_number,
            "raw_text": "Original page text",
            "cleaned_text": "Original page text",
            "character_count": 18,
            "is_low_content": False,
        }
        page_values.update(values)
        return PaperPage(**page_values)

    def test_table_columns_types_nullability_constraints_and_foreign_key(self):
        table = PaperPage.__table__
        columns = table.columns
        self.assertEqual(PaperPage.__tablename__, "paper_pages")
        self.assertIsInstance(columns["id"].type, Uuid)
        self.assertTrue(columns["id"].type.as_uuid)
        self.assertTrue(columns["id"].primary_key)
        self.assertFalse(columns["id"].nullable)
        self.assertIsInstance(columns["paper_id"].type, Uuid)
        self.assertIsInstance(columns["page_number"].type, Integer)
        self.assertIsInstance(columns["raw_text"].type, Text)
        self.assertIsInstance(columns["cleaned_text"].type, Text)
        self.assertIsInstance(columns["character_count"].type, Integer)
        self.assertIsInstance(columns["is_low_content"].type, Boolean)
        self.assertIsInstance(columns["lines_for_review"].type, JSON)
        for name in columns.keys():
            self.assertFalse(columns[name].nullable, name)

        foreign_key = next(iter(columns["paper_id"].foreign_keys))
        self.assertEqual(foreign_key.target_fullname, "papers.id")
        self.assertEqual(foreign_key.ondelete, "CASCADE")

        checks = {
            constraint.name: str(constraint.sqltext)
            for constraint in table.constraints
            if constraint.__class__.__name__ == "CheckConstraint"
        }
        self.assertEqual(
            checks,
            {
                "ck_paper_pages_positive_page_number": "page_number > 0",
                "ck_paper_pages_nonnegative_character_count": "character_count >= 0",
            },
        )
        unique_constraints = [
            constraint
            for constraint in table.constraints
            if constraint.__class__.__name__ == "UniqueConstraint"
        ]
        self.assertEqual(len(unique_constraints), 1)
        self.assertEqual(
            tuple(unique_constraints[0].columns.keys()), ("paper_id", "page_number")
        )
        self.assertEqual(unique_constraints[0].name, "uq_paper_pages_paper_id")

    async def test_sqlite_foreign_keys_are_enabled(self):
        async with self.engine.connect() as connection:
            result = await connection.execute(text("PRAGMA foreign_keys"))
        self.assertEqual(result.scalar_one(), 1)

    async def test_invalid_page_numbers_are_rejected(self):
        for page_number in (0, -1):
            async with self.session_factory() as session:
                paper = await self._make_paper(session)
                session.add(self._page(paper.id, page_number))
                with self.assertRaises(IntegrityError):
                    await session.flush()

    async def test_negative_character_count_is_rejected_and_zero_is_valid(self):
        async with self.session_factory() as session:
            paper = await self._make_paper(session)
            session.add(self._page(paper.id, 1, character_count=-1))
            with self.assertRaises(IntegrityError):
                await session.flush()

        async with self.session_factory() as session:
            paper = await self._make_paper(session)
            session.add(self._page(paper.id, 1, character_count=0))
            await session.commit()

    async def test_page_number_is_unique_within_a_paper(self):
        async with self.session_factory() as session:
            paper = await self._make_paper(session)
            session.add_all(
                [self._page(paper.id, 1), self._page(paper.id, 1)]
            )
            with self.assertRaises(IntegrityError):
                await session.flush()

    async def test_same_page_number_is_allowed_for_different_papers(self):
        async with self.session_factory() as session:
            first_paper = await self._make_paper(session, "first.pdf")
            second_paper = await self._make_paper(session, "second.pdf")
            session.add_all(
                [
                    self._page(first_paper.id, 1),
                    self._page(second_paper.id, 1),
                ]
            )
            await session.commit()

    async def test_review_json_round_trip_and_empty_list_default(self):
        review_item = {"line_number": 3, "text": "Q Z X J V B N M"}
        async with self.session_factory() as session:
            paper = await self._make_paper(session)
            empty_review_page = self._page(paper.id, 1)
            populated_review_page = self._page(
                paper.id, 2, lines_for_review=[review_item]
            )
            session.add_all([empty_review_page, populated_review_page])
            await session.commit()
            empty_id = empty_review_page.id
            populated_id = populated_review_page.id
            session.expire_all()
            loaded_empty = await session.get(PaperPage, empty_id)
            loaded_populated = await session.get(PaperPage, populated_id)
        self.assertEqual(loaded_empty.lines_for_review, [])
        self.assertEqual(loaded_populated.lines_for_review, [review_item])

    async def test_bidirectional_relationships_and_page_order(self):
        async with self.session_factory() as session:
            paper = await self._make_paper(session)
            second = self._page(paper.id, 2)
            first = self._page(paper.id, 1)
            session.add_all([second, first])
            await session.commit()
            paper_id = paper.id
            first_id = first.id
            second_id = second.id

            loaded_paper = await session.scalar(
                select(Paper)
                .where(Paper.id == paper_id)
                .options(selectinload(Paper.pages))
            )
            loaded_pages = list(loaded_paper.pages)
            loaded_first = await session.scalar(
                select(PaperPage)
                .where(PaperPage.id == first_id)
                .options(selectinload(PaperPage.paper))
            )
        self.assertEqual([page.page_number for page in loaded_pages], [1, 2])
        self.assertEqual([page.id for page in loaded_pages], [first_id, second_id])
        self.assertEqual(loaded_first.paper.id, paper_id)

    async def test_deleting_paper_cascades_to_pages(self):
        async with self.session_factory() as session:
            paper = await self._make_paper(session)
            paper_id = paper.id
            session.add_all([self._page(paper_id, 1), self._page(paper_id, 2)])
            await session.commit()
            await session.delete(paper)
            await session.commit()
            remaining_page_ids = await session.scalars(
                select(PaperPage.id).where(PaperPage.paper_id == paper_id)
            )
        self.assertEqual(list(remaining_page_ids), [])


if __name__ == "__main__":
    unittest.main()
