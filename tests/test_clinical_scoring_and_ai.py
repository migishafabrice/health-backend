import asyncio
import json
import time
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.core.config import settings
from app.services import ai_service as ai_module
from app.services.ai_service import GeminiAiService, clear_ai_cache
from diacare_ml.cdri.cdri_calculator import evaluate_clinical_cdri


async def _auth_user(client, username: str, password: str = "StrongPass123!"):
    reg = await client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": password, "nickname": username.split("@")[0]},
    )
    assert reg.status_code == 201, reg.text
    login = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert login.status_code == 200, login.text
    data = login.json()
    return data, {"Authorization": f"Bearer {data['access_token']}"}


@pytest.mark.anyio
async def test_analytics_insufficient_data_for_empty_user(client):
    user, headers = await _auth_user(client, "empty_user@example.com")

    resp = await client.get("/api/v1/analytics/summary", headers=headers)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["scoring"]["insufficient_data"] is True
    assert body["scoring"]["control_score"] is None
    assert body["scoring"]["cdri_score"] is None
    assert body["scoring"]["risk_level"] == "Insufficient Data"
    assert body["metrics"]["medication"]["applicable"] is False

    # ML endpoint also gracefully flags insufficient data instead of fabricating 7.2 HbA1c
    ml_resp = await client.post(f"/api/v1/ml/user-risk/{user['user_id']}", headers=headers)
    assert ml_resp.status_code == 200, ml_resp.text
    ml_body = ml_resp.json()
    assert ml_body["insufficient_data"] is True
    assert ml_body["control_score"] is None


@pytest.mark.anyio
async def test_analytics_optimal_mmol_hba1c_lifestyle_only_and_window_scaling(client):
    _, headers = await _auth_user(client, "optimal_user@example.com")
    today = date.today()
    start_30 = today - timedelta(days=29)

    # 1. Fasting glucose logged in mmol/L (5.5 mmol/L ≈ 99.1 mg/dL — optimal!)
    r = await client.post(
        "/api/v1/health/blood-sugar",
        json={
            "level": 5.5,
            "unit": "mmol/L",
            "type_measurement": "Fasting",
            "date_taken_on": str(today),
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text

    # 2. HbA1c logged in % (6.4% — must NOT contaminate glucose mg/dL average!)
    r = await client.post(
        "/api/v1/health/blood-sugar",
        json={
            "level": 6.4,
            "unit": "%",
            "type_measurement": "HbA1c",
            "date_taken_on": str(today - timedelta(days=10)),
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text

    # 3. Optimal BP with pulse
    r = await client.post(
        "/api/v1/health/blood-pressure",
        json={
            "systolic": 118,
            "diastolic": 76,
            "pulse": 68,
            "date_taken_on": str(today),
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text

    # 4. Optimal BMI (height 170 cm, weight 65 kg => 22.5)
    r = await client.post(
        "/api/v1/health/body-measurement",
        json={
            "weight_kg": 65.0,
            "height_cm": 170.0,
            "measurement_date": str(today),
            "measurement_time": "08:00:00",
        },
        headers=headers,
    )
    assert r.status_code == 201, r.text

    # 5. Exercise (180 min across window) + balanced meals (Moderate/Light)
    for offset in range(6):
        pa_r = await client.post(
            "/api/v1/health/physical-activity",
            json={
                "exercise_type": "Walking",
                "duration_minutes": 30,
                "exercise_date": str(today - timedelta(days=offset)),
                "exercise_time": "07:30:00",
            },
            headers=headers,
        )
        assert pa_r.status_code == 201, pa_r.text
        fi_r = await client.post(
            "/api/v1/health/food-intake",
            json={
                "food_description": "Grilled fish and greens",
                "meal_type": "Lunch",
                "portion_size": "Moderate",
                "intake_date": str(today - timedelta(days=offset)),
            },
            headers=headers,
        )
        assert fi_r.status_code == 201, fi_r.text

    # 6. Mild symptom included in daily log count
    await client.post(
        "/api/v1/health/symptom",
        json={
            "symptom_name": "Mild thirst",
            "severity": 1,
            "recorded_date": str(today),
        },
        headers=headers,
    )

    # Check 7-day window
    resp_7 = await client.get(
        f"/api/v1/analytics/summary?start_date={today - timedelta(days=6)}&end_date={today}",
        headers=headers,
    )
    assert resp_7.status_code == 200
    d7 = resp_7.json()
    assert d7["scoring"]["insufficient_data"] is False
    assert d7["scoring"]["risk_level"] == "Low"
    assert d7["scoring"]["control_score"] >= 85
    assert d7["scoring"]["red_flags"] == []
    # Glucose average must be ~99.1 mg/dL, NOT corrupted by 6.4% HbA1c
    assert 98.0 <= d7["metrics"]["glucose"]["fasting_avg_mgdl"] <= 100.0
    assert d7["metrics"]["glucose"]["hba1c_percent"] == 6.4
    # Zero prescriptions => medication N/A (not penalized!)
    assert d7["metrics"]["medication"]["applicable"] is False
    assert d7["metrics"]["medication"]["adherence"] is None
    assert d7["metrics"]["blood_pressure"]["latest_pulse"] == 68
    assert d7["metrics"]["activity"]["who_target_minutes"] == 128.6  # 6 days logged so far
    assert d7["metrics"]["diet"]["portion_breakdown"]["Moderate"] == 6
    # Today's log count includes glucose + bp + body + exercise + food + symptom = 6
    assert d7["daily_log_counts"][-1]["count"] == 6

    # A longer period does not add days from before the user started logging activity
    resp_30 = await client.get(
        f"/api/v1/analytics/summary?start_date={start_30}&end_date={today}",
        headers=headers,
    )
    assert resp_30.status_code == 200
    d30 = resp_30.json()
    assert d30["metrics"]["activity"]["who_target_minutes"] == 128.6
    assert d30["metrics"]["activity"]["compliance"] == 1.0


@pytest.mark.anyio
async def test_score_matches_the_app_when_no_symptoms_are_logged(client):
    _, headers = await _auth_user(client, "no_symptoms@example.com")
    r = await client.post(
        "/api/v1/health/blood-pressure",
        json={"systolic": 135, "diastolic": 75, "date_taken_on": str(date.today())},
        headers=headers,
    )
    assert r.status_code == 201, r.text

    resp = await client.get("/api/v1/analytics/summary", headers=headers)
    scoring = resp.json()["scoring"]
    # Same as ClinicalScoringService in the app: blood pressure is the only indicator
    assert scoring["sub_risks"] == {"blood_pressure": 0.4}
    assert scoring["control_score"] == 60


def test_control_score_rounds_halves_up_like_the_app():
    # These bring the CDRI to exactly 0.135, so the score is 86.5 before rounding
    result = evaluate_clinical_cdri(
        fasting_glucose=100.0, bmi=35.1, reported_symptoms=2.2
    )
    assert result["cdri_score"] == 0.135
    assert result["control_score"] == 87


@pytest.mark.anyio
async def test_single_hypoglycemia_excursion_cannot_be_averaged_away(client):
    user, headers = await _auth_user(client, "hypo_alert@example.com")
    today = date.today()

    # Normal fasting readings PLUS one severe Level 2 hypoglycemia reading (49 mg/dL)
    for val in (110.0, 115.0, 112.0, 49.0):
        r = await client.post(
            "/api/v1/health/blood-sugar",
            json={
                "level": val,
                "unit": "mg/dL",
                "type_measurement": "Fasting",
                "date_taken_on": str(today),
            },
            headers=headers,
        )
        assert r.status_code == 201

    resp = await client.get("/api/v1/analytics/summary", headers=headers)
    assert resp.status_code == 200
    scoring = resp.json()["scoring"]
    assert scoring["risk_level"] == "High"
    assert scoring["control_score"] <= 30
    assert any("hypoglycemia" in f.lower() for f in scoring["red_flags"])

    # Verify ML user-risk endpoint returns matching primary clinical risk & advisory ML
    ml_resp = await client.post(f"/api/v1/ml/user-risk/{user['user_id']}", headers=headers)
    assert ml_resp.status_code == 200, ml_resp.text
    ml_data = ml_resp.json()
    assert ml_data["risk_level"] == "High"
    assert ml_data["control_score"] <= 30
    assert ml_data["advisory_ml_risk_level"] in {"Low", "Moderate", "High"}


@pytest.mark.anyio
async def test_ai_recommendations_deterministic_fallback_and_gemini_interactions_lock(
    client, monkeypatch
):
    clear_ai_cache()
    _, headers = await _auth_user(client, "ai_patient@example.com")
    today = date.today()

    # Log severely elevated glucose (320 mg/dL) & high BP (165/98)
    await client.post(
        "/api/v1/health/blood-sugar",
        json={
            "level": 320.0,
            "unit": "mg/dL",
            "type_measurement": "Fasting",
            "date_taken_on": str(today),
        },
        headers=headers,
    )
    await client.post(
        "/api/v1/health/blood-pressure",
        json={"systolic": 165, "diastolic": 98, "date_taken_on": str(today)},
        headers=headers,
    )

    # 1. Deterministic fallback when Gemini key is absent
    monkeypatch.setattr(settings, "GEMINI_API_KEY", "")
    r_fallback = await client.post(
        "/api/v1/ai/recommendations",
        json={"start_date": str(today - timedelta(days=6)), "end_date": str(today)},
        headers=headers,
    )
    assert r_fallback.status_code == 200, r_fallback.text
    fb = r_fallback.json()
    assert fb["provider"] == "clinical_engine"
    assert fb["riskClassification"] == "High"
    assert fb["controlScore"] <= 30
    assert len(fb["redFlags"]) >= 1
    assert "Debug:" not in (fb["formattedText"] or "")

    # 2. Mock Gemini Interactions API client (SDK 3.x) — verify store=False, NO temperature,
    #    and verify authoritative clinical scores/redFlags CANNOT be overwritten by LLM output!
    clear_ai_cache()
    captured_kwargs = {}

    class _FakeInteractions:
        async def create(self, **kwargs):
            captured_kwargs.update(kwargs)
            payload = {
                "summary": "Custom Gemini coaching summary grounded in your readings.",
                "contributingFactors": ["Very high fasting glucose"],
                "selfManagement": {
                    "vitalSigns": [
                        {
                            "metric": "Fasting Glucose",
                            "valueLabel": "320 mg/dL",
                            "status": "critical",
                            "guidance": "Recheck blood glucose and contact your doctor promptly.",
                        }
                    ],
                    "behaviors": [
                        {
                            "area": "medicationAdherence",
                            "status": "notApplicable",
                            "guidance": "No active prescriptions recorded.",
                        }
                    ],
                },
                "symptomAnalysis": {"symptoms": [], "complicationPredictions": []},
                "recommendations": [
                    "Stay hydrated and seek timely medical evaluation for blood glucose >= 300 mg/dL."
                ],
                # Adversarial fields the LLM should NEVER be able to override:
                "controlScore": 99,
                "cdriScore": 0.01,
                "riskClassification": "Low",
                "redFlags": [],
            }
            return SimpleNamespace(output_text=json.dumps(payload))

    class _FakeGenai:
        class Client:
            def __init__(self, api_key: str):
                self.api_key = api_key
                self.aio = SimpleNamespace(interactions=_FakeInteractions())

    monkeypatch.setattr(settings, "GEMINI_API_KEY", "test-fake-key-for-mock-only")
    monkeypatch.setattr(ai_module, "_lazy_import_genai", lambda: _FakeGenai)

    r_gemini = await client.post(
        "/api/v1/ai/recommendations",
        json={"start_date": str(today - timedelta(days=6)), "end_date": str(today)},
        headers=headers,
    )
    assert r_gemini.status_code == 200, r_gemini.text
    g = r_gemini.json()
    assert g["provider"] == "gemini"
    assert g["summary"] == "Custom Gemini coaching summary grounded in your readings."
    # Verify PHI privacy & Gemini 3.5+/4 API rules
    assert captured_kwargs.get("store") is False
    assert "temperature" not in captured_kwargs
    assert "top_p" not in captured_kwargs
    assert "top_k" not in captured_kwargs
    assert captured_kwargs.get("system_instruction")
    # Interactions API structured output: the bare-schema form was removed in June 2026
    response_format = captured_kwargs["response_format"]
    assert response_format["type"] == "text"
    assert response_format["mime_type"] == "application/json"
    assert response_format["schema"]["type"] == "object"
    # Verify deterministic score & red-flag lock defeated LLM tampering!
    assert g["controlScore"] == fb["controlScore"] <= 30
    assert g["cdriScore"] == fb["cdriScore"] >= 0.70
    assert g["riskClassification"] == "High"
    assert g["redFlags"] == fb["redFlags"]


@pytest.mark.anyio
async def test_rate_limiter_enforces_429_when_enabled(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    # Login rate limit is 20 requests / 60 seconds
    for _ in range(20):
        resp = await client.post(
            "/api/v1/auth/login",
            json={"username": "nobody@example.com", "password": "WrongPassword1!"},
        )
        assert resp.status_code == 401
    blocked = await client.post(
        "/api/v1/auth/login",
        json={"username": "nobody@example.com", "password": "WrongPassword1!"},
    )
    assert blocked.status_code == 429


_ANALYTICS = {
    "period": {"start_date": "2026-12-24", "end_date": "2026-12-30"},
    "total_logs": 1,
    "metrics": {"glucose": {"fasting_avg_mgdl": 120.0}},
    "scoring": {"control_score": 80, "cdri_score": 0.2, "risk_level": "Low"},
}


@pytest.mark.anyio
@pytest.mark.parametrize("all_slow", [False, True])
async def test_slow_gemini_model_does_not_hold_up_the_answer(monkeypatch, all_slow):
    clear_ai_cache()
    calls = []

    class _Interactions:
        async def create(self, **kwargs):
            calls.append(kwargs)
            if all_slow or len(calls) == 1:
                await asyncio.sleep(30)
            return SimpleNamespace(output_text=json.dumps({"summary": "From the second model"}))

    client = SimpleNamespace(aio=SimpleNamespace(interactions=_Interactions()))
    monkeypatch.setattr(
        ai_module, "_lazy_import_genai", lambda: SimpleNamespace(Client=lambda api_key: client)
    )
    monkeypatch.setattr(ai_module, "_MODEL_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr(ai_module, "_TOTAL_TIMEOUT_SECONDS", 0.5)

    started = time.monotonic()
    result = await GeminiAiService(api_key="fake").analyze_from_analytics(_ANALYTICS, user_id=1)

    assert time.monotonic() - started < 5
    assert calls[0]["generation_config"] == {"thinking_level": "low"}
    if all_slow:
        assert result.provider == "clinical_engine"
    else:
        assert result.model == calls[1]["model"] != calls[0]["model"]
        assert result.summary == "From the second model"
