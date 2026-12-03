"""Paper ORM model."""
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


class Paper(Base):
    __tablename__ = "papers"
    __table_args__ = (
        CheckConstraint(
            "(user_id IS NOT NULL AND guest_session_id IS NULL) "
            "OR (user_id IS NULL AND guest_session_id IS NOT NULL)",
            name="exactly_one_owner",
        ),
        CheckConstraint("file_size_bytes > 0", name="positive_file_size"),
        CheckConstraint(
            "page_count IS NULL OR page_count > 0",
            name="positive_page_count",
        ),
        CheckConstraint(
            "processing_status IN ('pending', 'processing', 'completed', 'failed')",
            name="valid_processing_status",
        ),
        Index("ix_papers_user_id", "user_id"),
        Index("ix_papers_guest_session_id", "guest_session_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
    )
    guest_session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("guest_sessions.id", ondelete="CASCADE"),
        nullable=True,
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    extracted_title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    file_size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(127), nullable=False)
    research_structure_json: Mapped[dict[str, Any] | None] = mapped_column(
        JSON, nullable=True
    )
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processing_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="pending"
    )
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now, onupdate=utc_now
    )

    user: Mapped["User | None"] = relationship(
        back_populates="papers", passive_deletes="all"
    )
    guest_session: Mapped["GuestSession | None"] = relationship(
        back_populates="papers", passive_deletes="all"
    )
    pages: Mapped[list["PaperPage"]] = relationship(
        back_populates="paper",
        passive_deletes="all",
        order_by="PaperPage.page_number",
    )
