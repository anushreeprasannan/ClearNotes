"""FastAPI dependencies for resolving the current guest session."""

from fastapi import Cookie, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import GUEST_SESSION_COOKIE_NAME
from app.db.session import get_db
from app.guest_sessions import get_valid_guest_session
from app.models import GuestSession


async def get_current_guest_session(
    guest_token: str | None = Cookie(
        default=None,
        alias=GUEST_SESSION_COOKIE_NAME,
    ),
    db: AsyncSession = Depends(get_db),
) -> GuestSession:
    """Return the valid guest session represented by the request cookie."""
    if guest_token is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid guest session is required.",
        )

    try:
        guest_session = await get_valid_guest_session(db, guest_token)
    except ValueError:
        guest_session = None

    if guest_session is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid guest session is required.",
        )
    return guest_session
