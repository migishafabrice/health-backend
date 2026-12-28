from datetime import date
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.models import Profile
from app.services.clinical_analytics_service import ClinicalAnalyticsService

router = APIRouter()


@router.get("/summary")
async def get_analytics_summary(
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
) -> Dict[str, Any]:
    """
    Unified clinical analytics, Control Score (0-100), CDRI (0.0-1.0),
    red flags, and guideline explanations for the authenticated user.
    """
    return await ClinicalAnalyticsService.build_user_analytics(
        db=db,
        user=current_user,
        start_date=start_date,
        end_date=end_date,
    )
