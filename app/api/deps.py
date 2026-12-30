from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_db
from app.core.security import TokenValidationError, decode_token
from app.models.models import AuthSession, Profile

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_STR}/auth/login/form")


async def get_current_user(
    db: AsyncSession = Depends(get_db),
    token: str = Depends(oauth2_scheme),
) -> Profile:
    """Return the signed-in user. The token's session must still be open."""
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(token, expected_type="access")
        user_id_str = payload.get("sub")
        if user_id_str is None:
            raise credentials_exception
        user_id = int(user_id_str)
        session_id = str(payload["sid"])
    except (TokenValidationError, KeyError, ValueError, TypeError):
        raise credentials_exception

    result = await db.execute(
        select(Profile)
        .join(AuthSession, AuthSession.user_id == Profile.id)
        .where(
            AuthSession.id == session_id,
            AuthSession.expires_at > datetime.now(timezone.utc),
            Profile.id == user_id,
            Profile.deleted_at.is_(None),
        )
    )
    user = result.scalars().first()
    if user is None:
        raise credentials_exception
    return user
