import asyncio
import os
import sys

# Ensure app module is in python path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.core.config import settings
from app.schemas.auth import UserRegister, UserLogin
from app.schemas.health import SyncPayload, BloodSugarCreate
from app.schemas.ai import AiRecommendationRequest
from app.services.ai_service import GeminiAiService


def test_imports():
    print("[1/3] Testing backend imports and configuration...")
    assert settings.PROJECT_NAME == "Diacare Health Backend"
    assert settings.API_V1_STR == "/api/v1"
    print("  -> Configuration loaded successfully.")
    print("  -> Database URL (Async):", settings.DATABASE_URL_ASYNC)


def test_schemas():
    print("[2/3] Testing Pydantic schema validation...")
    user = UserRegister(username="testuser", password="password123", nickname="Test")
    assert user.username == "testuser"

    sync_payload = SyncPayload(
        user_id=1,
        blood_sugar=[
            {
                "local_id": 10,
                "blood_sugar_level": 115.5,
                "blood_measurement_unit": "mg/dL",
                "blood_measurement_context": "Fasting",
            }
        ],
    )
    assert sync_payload.user_id == 1
    assert len(sync_payload.blood_sugar) == 1
    print("  -> Schemas validated successfully.")


async def test_gemini_service():
    print("[3/3] Testing Gemini AI Service initialization & payload building...")
    service = GeminiAiService()
    test_payload = {
        "patientProfile": {"id": 1, "sex": "Male", "age": 54},
        "monitoring": {
            "latestBloodSugar": [{"level": 140, "unit": "mg/dL", "context": "Fasting"}]
        },
        "history": [],
    }
    print("  -> Invoking Gemini AI model...")
    res = await service.analyze(test_payload)
    print(f"  -> Provider: {res.provider}, Model: {res.model}")
    print(f"  -> Summary: {res.summary}")
    print("  -> Gemini AI test completed.")


if __name__ == "__main__":
    test_imports()
    test_schemas()
    if settings.GEMINI_API_KEY:
        asyncio.run(test_gemini_service())
    else:
        print("[3/3] GEMINI_API_KEY not set in environment, skipping live AI network call.")
    print("\n--- ALL BACKEND CHECKS PASSED ---")
