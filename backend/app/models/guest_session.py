"""Guest session ORM model."""
import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.types import UTCDateTime, utc_now


class GuestSession(Base):
    __tablename__ = "guest_sessions"
    __table_args__ = (
        CheckConstraint(
            "(claimed_by_user_id IS NULL AND claimed_at IS NULL) "
            "OR (claimed_by_user_id IS NOT NULL AND claimed_at IS NOT NULL)",
            name="claim_fields_match",
        ),
        CheckConstraint(
            "length(token_hash) = 64",
            name="token_hash_length_64",
        ),
        Index("ix_guest_sessions_expires_at", "expires_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        UTCDateTime(), nullable=False, default=utc_now
    )
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime(), nullable=False)
    claimed_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id"), nullable=True
    )
    claimed_at: Mapped[datetime | None] = mapped_column(
        UTCDateTime(), nullable=True
    )

    papers: Mapped[list["Paper"]] = relationship(
        back_populates="guest_session", passive_deletes="all"
    )
