import logging
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.models import (
    BloodPressure,
    BloodSugar,
    FoodIntake,
    Profile,
    Symptom,
)
from app.schemas.ai import AiAnalysisResultSchema, AiRecommendationRequest
from app.services.ai_service import GeminiAiService

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/recommendations", response_model=AiAnalysisResultSchema)
async def get_ai_recommendations(
    request: AiRecommendationRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Generate Gemini AI Type 2 Diabetes self-management recommendations.
    Accepts request payload directly, or queries DB records for user_id.
    """
    user_id = request.user_id

    # If explicit payload supplied, use it
    if request.patientProfile and request.monitoring:
        payload = {
            "patientProfile": request.patientProfile,
            "monitoring": request.monitoring,
            "history": request.history or [],
        }
    else:
        # Aggregate user records from PostgreSQL DB
        profile_res = await db.execute(select(Profile).where(Profile.id == user_id))
        user = profile_res.scalars().first()

        bs_res = await db.execute(
            select(BloodSugar).where(BloodSugar.user_id == user_id).order_by(BloodSugar.created_at.desc()).limit(10)
        )
        blood_sugars = bs_res.scalars().all()

        bp_res = await db.execute(
            select(BloodPressure).where(BloodPressure.user_id == user_id).order_by(BloodPressure.created_at.desc()).limit(10)
        )
        blood_pressures = bp_res.scalars().all()

        fi_res = await db.execute(
            select(FoodIntake).where(FoodIntake.user_id == user_id).order_by(FoodIntake.created_at.desc()).limit(10)
        )
        food_intakes = fi_res.scalars().all()

        sym_res = await db.execute(
            select(Symptom).where(Symptom.user_id == user_id).order_by(Symptom.created_at.desc()).limit(10)
        )
        symptoms = sym_res.scalars().all()

        payload = {
            "patientProfile": {
                "id": user_id,
                "username": user.username if user else f"User_{user_id}",
                "sex": user.sex if user else "Unknown",
                "dob": str(user.dob) if user and user.dob else "Unknown",
                "first_diagnosis_date": str(user.first_diagnosis_date) if user and user.first_diagnosis_date else "Unknown",
                "smoking_status": user.smoking_status if user else "Unknown",
                "alcohol_consumption": user.alcohol_consumption if user else "Unknown",
            },
            "monitoring": {
                "latestBloodSugar": [
                    {
                        "level": float(b.level),
                        "unit": b.unit,
                        "context": b.meal_relation,
                        "date": str(b.date_taken_on) if b.date_taken_on else None,
                    }
                    for b in blood_sugars
                ],
                "latestBloodPressure": [
                    {
                        "systolic": b.systolic,
                        "diastolic": b.diastolic,
                        "pulse": b.pulse,
                        "date": str(b.date_taken_on) if b.date_taken_on else None,
                    }
                    for b in blood_pressures
                ],
            },
            "history": [
                {
                    "food": [f.food_description for f in food_intakes],
                    "symptoms": [s.symptom_name for s in symptoms],
                }
            ],
        }

    ai_service = GeminiAiService()
    result = await ai_service.analyze(payload)
    return result
