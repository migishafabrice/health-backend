"""Server-side login sessions. A token works only while its session row exists."""

import logging
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.models import AuthSession

logger = logging.getLogger(__name__)

# A phone can lose the reply to a refresh, or send two at once, so the previous
# refresh token stays usable for a moment. After that, reuse means it was copied.
_REUSE_GRACE = timedelta(seconds=60)


def _expiry(now: datetime) -> datetime:
    return now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)


async def open_session(db: AsyncSession, user_id: int) -> Tuple[str, str]:
    """Add a session and return (session_id, refresh_jti). The caller commits."""
    now = datetime.now(timezone.utc)
    await db.execute(
        delete(AuthSession).where(
            AuthSession.user_id == user_id, AuthSession.expires_at <= now
        )
    )
    session = AuthSession(
        id=str(uuid.uuid4()),
        user_id=user_id,
        refresh_jti=str(uuid.uuid4()),
        expires_at=_expiry(now),
    )
    db.add(session)
    await db.flush()
    return session.id, session.refresh_jti


async def rotate_session(
    db: AsyncSession, user_id: int, session_id: str, refresh_jti: str
) -> Optional[str]:
    """Exchange a refresh token's ID for the next one, or return None if refused."""
    now = datetime.now(timezone.utc)
    new_jti = str(uuid.uuid4())
    this_session = (AuthSession.id == session_id, AuthSession.user_id == user_id)

    rotated = await db.execute(
        update(AuthSession)
        .where(
            *this_session,
            AuthSession.refresh_jti == refresh_jti,
            AuthSession.expires_at > now,
        )
        .values(
            refresh_jti=new_jti,
            previous_jti=refresh_jti,
            rotated_at=now,
            expires_at=_expiry(now),
        )
        .execution_options(synchronize_session=False)
    )
    if rotated.rowcount == 1:
        await db.commit()
        return new_jti

    current_jti = await db.scalar(
        select(AuthSession.refresh_jti).where(
            *this_session,
            AuthSession.previous_jti == refresh_jti,
            AuthSession.rotated_at > now - _REUSE_GRACE,
            AuthSession.expires_at > now,
        )
    )
    if current_jti is not None:
        return current_jti

    ended = await db.execute(
        delete(AuthSession)
        .where(*this_session)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    if ended.rowcount:
        logger.warning(
            "Ended a session of user_id=%s: an old refresh token was reused", user_id
        )
    return None


async def close_session(db: AsyncSession, user_id: int, session_id: str) -> None:
    await db.execute(
        delete(AuthSession)
        .where(AuthSession.id == session_id, AuthSession.user_id == user_id)
        .execution_options(synchronize_session=False)
    )


async def close_all_sessions(db: AsyncSession, user_id: int) -> None:
    await db.execute(
        delete(AuthSession)
        .where(AuthSession.user_id == user_id)
        .execution_options(synchronize_session=False)
    )
