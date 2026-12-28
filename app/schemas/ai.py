from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class AiRecommendationRequest(BaseModel):
    user_id: Optional[int] = None  # Derived from authenticated JWT user
    start_date: Optional[str] = Field(default=None, max_length=32)
    end_date: Optional[str] = Field(default=None, max_length=32)
    patientProfile: Optional[Dict[str, Any]] = None
    monitoring: Optional[Dict[str, Any]] = None
    history: Optional[List[Dict[str, Any]]] = None


class ConfidenceSchema(BaseModel):
    level: str = "Moderate"
    reason: str = ""
    dataGaps: List[str] = Field(default_factory=list)


class VitalSignInsightSchema(BaseModel):
    metric: str
    valueLabel: str
    status: str  # optimal | good | elevated | high | low | critical | unknown
    guidance: str


class BehaviorInsightSchema(BaseModel):
    area: str  # diet | exercise | medicationAdherence
    status: str  # good | needsImprovement | notApplicable
    guidance: str


class SelfManagementSchema(BaseModel):
    vitalSigns: List[VitalSignInsightSchema] = Field(default_factory=list)
    behaviors: List[BehaviorInsightSchema] = Field(default_factory=list)


class SymptomInsightSchema(BaseModel):
    symptom: str
    status: str  # good | concerning | urgent
    guidance: str
    linkedBehavior: Optional[str] = None


class ComplicationPredictionSchema(BaseModel):
    area: str
    riskLevel: str
    insight: str
    requiresClinicianReview: bool = False


class SymptomAnalysisSchema(BaseModel):
    symptoms: List[SymptomInsightSchema] = Field(default_factory=list)
    complicationPredictions: List[ComplicationPredictionSchema] = Field(
        default_factory=list
    )


class AiAnalysisResultSchema(BaseModel):
    provider: str = "gemini"
    model: Optional[str] = None
    insufficientData: bool = False
    controlScore: Optional[int] = None  # 0-100 (higher = better control)
    cdriScore: Optional[float] = None  # 0.0-1.0 (higher = higher risk)
    riskClassification: Optional[str] = None  # Low | Moderate | High | Insufficient Data
    ratingLabel: Optional[str] = None  # Optimal Control | Good Control | Moderate Control | Needs Attention
    advisoryMlRiskLevel: Optional[str] = None
    redFlags: List[str] = Field(default_factory=list)
    confidence: Optional[ConfidenceSchema] = None
    contributingFactors: List[str] = Field(default_factory=list)
    summary: Optional[str] = None
    selfManagement: Optional[SelfManagementSchema] = None
    symptomAnalysis: Optional[SymptomAnalysisSchema] = None
    recommendations: List[str] = Field(default_factory=list)
    formattedText: Optional[str] = None
