import os
import sys

# Ensure app module and project root are in python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from app.api.v1.ml import get_predictor
from app.core.config import settings
from app.schemas.auth import UserRegister
from app.schemas.ml import PatientMlInput


def test_imports():
    print("[1/3] Testing backend imports and configuration...")
    assert settings.PROJECT_NAME == "DiaCare Health Backend"
    assert settings.API_V1_STR == "/api/v1"
    # Never print DB connection strings or secrets to stdout
    scheme = settings.DATABASE_URL_ASYNC.split("://", 1)[0]
    print(f"  -> Configuration loaded successfully (db_driver={scheme}).")


def test_schemas():
    print("[2/3] Testing Pydantic schema validation...")
    user = UserRegister(username="testuser", password="password123", nickname="Test")
    assert user.username == "testuser"

    ml_input = PatientMlInput(
        fasting_blood_glucose=140.0,
        hba1c=7.5,
        medication_adherence=0.8,
        dietary_behaviour=0.7,
        physical_activity=0.6,
        blood_pressure=130.0,
        bmi=27.0,
        reported_symptoms=3.0,
    )
    assert ml_input.fasting_blood_glucose == 140.0
    print("  -> Schemas validated successfully.")


def test_ml_predictor():
    print("[3/3] Testing DiaCare Machine Learning Predictor...")
    predictor = get_predictor()
    res = predictor.predict_risk(
        {
            "fasting_blood_glucose": 140.0,
            "hba1c": 7.5,
            "medication_adherence": 0.8,
            "dietary_behaviour": 0.7,
            "physical_activity": 0.6,
            "blood_pressure": 130.0,
            "bmi": 27.0,
            "reported_symptoms": 3.0,
        }
    )
    print(f"  -> Predicted Risk Level: {res['risk_level']}")
    print(f"  -> Calculated CDRI Score: {res['cdri_score']}")
    print("  -> ML Predictor test passed.")


if __name__ == "__main__":
    test_imports()
    test_schemas()
    test_ml_predictor()
    print("\n--- ALL BACKEND CHECKS PASSED ---")
