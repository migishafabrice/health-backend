import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.api.v1.ml import get_predictor
from app.core.log_utils import describe_error
from app.core.rate_limit import RateLimiter
from app.models.models import Profile
from app.schemas.ai import AiAnalysisResultSchema, AiRecommendationRequest
from app.services.ai_service import GeminiAiService
from app.services.clinical_analytics_service import ClinicalAnalyticsService

router = APIRouter()
logger = logging.getLogger(__name__)

_ai_rate_limit = RateLimiter(max_requests=20, window_seconds=60, scope="ai_recommendations")


def _parse_optional_date(raw: Optional[str]) -> Optional[date]:
    if not raw:
        return None
    try:
        return date.fromisoformat(raw.strip().split("T", 1)[0])
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date and end_date must be valid ISO dates (YYYY-MM-DD).",
        )


@router.post(
    "/recommendations",
    response_model=AiAnalysisResultSchema,
    dependencies=[Depends(_ai_rate_limit)],
)
async def get_ai_recommendations(
    request: AiRecommendationRequest,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """
    Generate authenticated Type 2 Diabetes coaching & insights strictly grounded
    in ClinicalAnalyticsService (all 8 health tables, selected date range, ADA/WHO targets).
    """
    if request.user_id is not None and request.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to request AI insights for another user",
        )

    start_d = _parse_optional_date(request.start_date)
    end_d = _parse_optional_date(request.end_date)

    analytics = await ClinicalAnalyticsService.build_user_analytics(
        db=db,
        user=current_user,
        start_date=start_d,
        end_date=end_d,
    )

    advisory_ml_risk: Optional[str] = None
    if not analytics["scoring"]["insufficient_data"]:
        try:
            fv = analytics["ml_feature_vector"]
            predictor = get_predictor()
            ml_out = predictor.predict_risk(fv)
            advisory_ml_risk = ml_out.get("advisory_ml_risk_level")
        except Exception as exc:
            logger.info("Advisory ML skipped for AI context (%s)", describe_error(exc))

    ai_service = GeminiAiService()
    return await ai_service.analyze_from_analytics(
        analytics=analytics,
        user_id=current_user.id,
        advisory_ml_risk=advisory_ml_risk,
    )
