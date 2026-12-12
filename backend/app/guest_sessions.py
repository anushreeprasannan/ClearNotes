"""Service functions for issuing and validating guest sessions."""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.types import utc_now
from app.models import GuestSession


DEFAULT_GUEST_SESSION_LIFETIME = timedelta(days=30)
_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}\Z")


def generate_guest_token() -> str:
    """Generate an opaque URL-safe token with 32 bytes of secure entropy."""
    return secrets.token_urlsafe(32)


def hash_guest_token(token: str) -> str:
    """Return the SHA-256 hex digest for a well-formed guest token."""
    if not isinstance(token, str) or not token:
        raise ValueError("Guest token must be a non-empty string.")
    if not _TOKEN_PATTERN.fullmatch(token):
        raise ValueError("Guest token has an invalid format.")
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


async def create_guest_session(
    db: AsyncSession,
    lifetime: timedelta = DEFAULT_GUEST_SESSION_LIFETIME,
) -> tuple[GuestSession, str]:
    """Add and flush a new session; return its record and one-time raw token.

    The caller owns the transaction and must commit or roll it back.
    """
    if not isinstance(lifetime, timedelta) or lifetime <= timedelta(0):
        raise ValueError("Guest session lifetime must be a positive timedelta.")

    token = generate_guest_token()
    created_at = utc_now()
    guest_session = GuestSession(
        token_hash=hash_guest_token(token),
        created_at=created_at,
        expires_at=created_at + lifetime,
    )
    db.add(guest_session)
    await db.flush()
    return guest_session, token


async def get_valid_guest_session(
    db: AsyncSession,
    token: str,
) -> GuestSession | None:
    """Find an unexpired, unclaimed guest session for a presented token."""
    token_hash = hash_guest_token(token)
    guest_session = await db.scalar(
        select(GuestSession).where(GuestSession.token_hash == token_hash)
    )
    if guest_session is None:
        return None

    now = utc_now()
    if (
        guest_session.expires_at <= now
        or guest_session.claimed_by_user_id is not None
        or guest_session.claimed_at is not None
    ):
        return None
    return guest_session
