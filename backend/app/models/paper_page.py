"""Per-page extracted and preprocessed paper text."""
import uuid
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    ForeignKey,
    Integer,
    JSON,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class PaperPage(Base):
    __tablename__ = "paper_pages"
    __table_args__ = (
        CheckConstraint("page_number > 0", name="positive_page_number"),
        CheckConstraint(
            "character_count >= 0", name="nonnegative_character_count"
        ),
        UniqueConstraint("paper_id", "page_number"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    paper_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("papers.id", ondelete="CASCADE"),
        nullable=False,
    )
    page_number: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    cleaned_text: Mapped[str] = mapped_column(Text, nullable=False)
    character_count: Mapped[int] = mapped_column(Integer, nullable=False)
    is_low_content: Mapped[bool] = mapped_column(Boolean, nullable=False)
    lines_for_review: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )

    paper: Mapped["Paper"] = relationship(back_populates="pages")
