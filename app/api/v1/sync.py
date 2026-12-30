import logging

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.log_utils import describe_error
from app.core.rate_limit import RateLimiter
from app.models.models import Profile
from app.schemas.health import SyncPayload, SyncResponse
from app.services.sync_service import SyncDataService

router = APIRouter()
logger = logging.getLogger(__name__)

_sync_rate_limit = RateLimiter(max_requests=60, window_seconds=60, scope="sync")


@router.post("", response_model=SyncResponse, dependencies=[Depends(_sync_rate_limit)])
@router.post("/", response_model=SyncResponse, dependencies=[Depends(_sync_rate_limit)])
async def sync_data(
    payload: SyncPayload,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """
    Authenticated offline-first bidirectional sync endpoint.
    Strictly scoped to the authenticated JWT user (current_user.id).
    """
    if payload.user_id is not None and payload.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to sync records for another user",
        )
    user_id = current_user.id
    try:
        return await SyncDataService.process_sync(db, payload, user_id=user_id)
    except HTTPException:
        raise
    except Exception as exc:
        logger.error(
            "Sync failed for user_id=%s (%s)", user_id, describe_error(exc)
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to synchronize health records. Please try again.",
        )
