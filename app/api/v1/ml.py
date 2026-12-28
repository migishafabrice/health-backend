"""
FastAPI router for DiaCare Clinical Risk Scoring & Advisory Machine Learning endpoints.
"""

import logging
import sys
from datetime import date
from pathlib import Path
from typing import Optional

# Ensure project root is in sys.path for diacare_ml imports
project_root = str(Path(__file__).resolve().parent.parent.parent.parent.parent)
if project_root not in sys.path:
    sys.path.insert(0, project_root)

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.rate_limit import RateLimiter
from app.models.models import Profile
from app.schemas.ml import PatientMlInput, RecommendationDetail, RiskPredictionResponse
from app.services.clinical_analytics_service import ClinicalAnalyticsService
from diacare_ml.decision_support.recommendation_engine import generate_recommendations
from diacare_ml.model.predict import DiaCarePredictor

logger = logging.getLogger(__name__)
router = APIRouter()

_ml_rate_limit = RateLimiter(max_requests=60, window_seconds=60, scope="ml_risk")
predictor: Optional[DiaCarePredictor] = None


def get_predictor() -> DiaCarePredictor:
    global predictor
    if predictor is None:
        try:
            predictor = DiaCarePredictor()
        except Exception as exc:
            logger.error("Failed to load DiaCare ML predictor (%s)", type(exc).__name__)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Risk prediction service temporarily unavailable.",
            )
    return predictor


@router.post(
    "/predict-risk",
    response_model=RiskPredictionResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(_ml_rate_limit)],
)
async def predict_risk(
    data: PatientMlInput,
    current_user: Profile = Depends(get_current_user),
):
    """
    Authenticated risk assessment combining deterministic ADA/WHO clinical scoring
    with advisory Random Forest classification and rule-based decision support.
    """
    ml_predictor = get_predictor()
    try:
        input_dict = data.model_dump()
        prediction_output = ml_predictor.predict_risk(input_dict)
        decision_support_output = generate_recommendations(prediction_output)

        return RiskPredictionResponse(
            cdri_score=prediction_output["cdri_score"],
            control_score=prediction_output["control_score"],
            risk_level=prediction_output["risk_level"],
            advisory_ml_risk_level=prediction_output.get("advisory_ml_risk_level"),
            advisory_ml_probabilities=prediction_output.get("probabilities", {}),
            probabilities=prediction_output["probabilities"],
            is_advisory=True,
            insufficient_data=False,
            data_gaps=prediction_output.get("data_gaps", []),
            red_flags=decision_support_output.get("red_flags", []),
            explanations=decision_support_output["explanations"],
            recommendations=[
                RecommendationDetail(**rec)
                for rec in decision_support_output["recommendations"]
            ],
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    except Exception as exc:
        logger.error("Error during risk prediction (%s)", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to compute risk prediction.",
        )


@router.post(
    "/user-risk/{user_id}",
    response_model=RiskPredictionResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(_ml_rate_limit)],
)
async def predict_user_risk_from_db(
    user_id: int,
    start_date: Optional[date] = Query(default=None),
    end_date: Optional[date] = Query(default=None),
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """
    Authenticated DB-backed risk assessment using real ClinicalAnalyticsService
    feature extraction (zero fabricated defaults; soft-deleted records excluded).
    """
    if user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access another user's risk assessment",
        )

    analytics = await ClinicalAnalyticsService.build_user_analytics(
        db=db,
        user=current_user,
        start_date=start_date,
        end_date=end_date,
    )
    scoring = analytics["scoring"]

    if scoring["insufficient_data"]:
        return RiskPredictionResponse(
            cdri_score=0.0,
            control_score=None,
            risk_level="Insufficient Data",
            advisory_ml_risk_level=None,
            advisory_ml_probabilities={},
            probabilities={},
            is_advisory=True,
            insufficient_data=True,
            data_gaps=scoring["data_gaps"],
            red_flags=scoring["red_flags"],
            explanations=analytics["explanations"],
            recommendations=[
                RecommendationDetail(**rec) for rec in analytics["recommendations"]
            ],
        )

    advisory_ml_risk = None
    ml_probs = {}
    try:
        ml_predictor = get_predictor()
        ml_out = ml_predictor.predict_risk(analytics["ml_feature_vector"])
        advisory_ml_risk = ml_out.get("advisory_ml_risk_level")
        ml_probs = ml_out.get("probabilities", {})
    except Exception as exc:
        logger.info("Advisory ML inference skipped (%s)", type(exc).__name__)

    return RiskPredictionResponse(
        cdri_score=scoring["cdri_score"],
        control_score=scoring["control_score"],
        risk_level=scoring["risk_level"],
        advisory_ml_risk_level=advisory_ml_risk,
        advisory_ml_probabilities=ml_probs,
        probabilities=ml_probs,
        is_advisory=True,
        insufficient_data=False,
        data_gaps=scoring["data_gaps"],
        red_flags=scoring["red_flags"],
        explanations=analytics["explanations"],
        recommendations=[
            RecommendationDetail(**rec) for rec in analytics["recommendations"]
        ],
    )
