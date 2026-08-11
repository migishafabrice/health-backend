from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.schemas.health import SyncPayload, SyncResponse
from app.services.sync_service import SyncDataService

router = APIRouter()


@router.post("", response_model=SyncResponse)
@router.post("/", response_model=SyncResponse)
async def sync_data(
    payload: SyncPayload,
    db: AsyncSession = Depends(get_db),
):
    """
    Offline-first sync endpoint.
    Accepts sync payload containing user records for blood pressure, blood sugar,
    food intake, physical activity, medications, appointments, symptoms.
    """
    try:
        return await SyncDataService.process_sync(db, payload)
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Sync error: {str(e)}",
        )
