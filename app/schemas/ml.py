"""
Pydantic schemas for Machine Learning Complication Risk Assessment (Advisory)
and Deterministic Clinical Scoring.
"""

import math
from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class PatientMlInput(BaseModel):
    fasting_blood_glucose: float = Field(
        ...,
        ge=20.0,
        le=800.0,
        json_schema_extra={"example": 135.0},
        description="Fasting blood glucose level in mg/dL (20–800)",
    )
    hba1c: float = Field(
        ...,
        ge=3.0,
        le=20.0,
        json_schema_extra={"example": 7.2},
        description="HbA1c level in % (3.0–20.0)",
    )
    medication_adherence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        json_schema_extra={"example": 0.85},
        description="Medication adherence score [0.0 to 1.0]",
    )
    dietary_behaviour: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        json_schema_extra={"example": 0.70},
        description="Dietary compliance score [0.0 to 1.0]",
    )
    physical_activity: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        json_schema_extra={"example": 0.60},
        description="Physical activity compliance score [0.0 to 1.0]",
    )
    blood_pressure: float = Field(
        ...,
        ge=40.0,
        le=300.0,
        json_schema_extra={"example": 128.0},
        description="Systolic blood pressure in mmHg (40–300)",
    )
    diastolic_bp: Optional[float] = Field(
        default=None,
        ge=20.0,
        le=200.0,
        json_schema_extra={"example": 80.0},
        description="Optional diastolic blood pressure in mmHg (20–200)",
    )
    bmi: float = Field(
        ...,
        ge=10.0,
        le=90.0,
        json_schema_extra={"example": 26.5},
        description="Body Mass Index in kg/m² (10–90)",
    )
    reported_symptoms: float = Field(
        ...,
        ge=0.0,
        le=10.0,
        json_schema_extra={"example": 2.0},
        description="Reported symptom severity score [0.0 to 10.0]",
    )

    @field_validator(
        "fasting_blood_glucose",
        "hba1c",
        "medication_adherence",
        "dietary_behaviour",
        "physical_activity",
        "blood_pressure",
        "diastolic_bp",
        "bmi",
        "reported_symptoms",
    )
    @classmethod
    def _ensure_finite(cls, value: Optional[float]) -> Optional[float]:
        if value is not None and not math.isfinite(value):
            raise ValueError("Input must be a finite numeric value")
        return value


class RecommendationDetail(BaseModel):
    category: str
    priority: str
    action: str
    rationale: str


class RiskPredictionResponse(BaseModel):
    cdri_score: float
    control_score: Optional[int] = None
    risk_level: str
    advisory_ml_risk_level: Optional[str] = None
    advisory_ml_probabilities: Dict[str, float] = Field(default_factory=dict)
    probabilities: Dict[str, float] = Field(default_factory=dict)
    is_advisory: bool = True
    insufficient_data: bool = False
    data_gaps: List[str] = Field(default_factory=list)
    red_flags: List[str] = Field(default_factory=list)
    explanations: List[str] = Field(default_factory=list)
    recommendations: List[RecommendationDetail] = Field(default_factory=list)
