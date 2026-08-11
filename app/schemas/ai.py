from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class AiRecommendationRequest(BaseModel):
    user_id: int
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    patientProfile: Optional[Dict[str, Any]] = None
    monitoring: Optional[Dict[str, Any]] = None
    history: Optional[List[Dict[str, Any]]] = None


class ConfidenceSchema(BaseModel):
    level: str = "Moderate"
    reason: str = ""
    dataGaps: List[str] = []


class VitalSignInsightSchema(BaseModel):
    metric: str
    valueLabel: str
    status: str
    guidance: str


class BehaviorInsightSchema(BaseModel):
    area: str
    status: str
    guidance: str


class SelfManagementSchema(BaseModel):
    vitalSigns: List[VitalSignInsightSchema] = []
    behaviors: List[BehaviorInsightSchema] = []


class SymptomInsightSchema(BaseModel):
    symptom: str
    status: str
    guidance: str
    linkedBehavior: Optional[str] = None


class ComplicationPredictionSchema(BaseModel):
    area: str
    riskLevel: str
    insight: str
    requiresClinicianReview: bool = False


class SymptomAnalysisSchema(BaseModel):
    symptoms: List[SymptomInsightSchema] = []
    complicationPredictions: List[ComplicationPredictionSchema] = []


class AiAnalysisResultSchema(BaseModel):
    provider: str = "gemini"
    model: Optional[str] = None
    confidence: Optional[ConfidenceSchema] = None
    cdriScore: Optional[float] = None
    riskClassification: Optional[str] = None
    contributingFactors: List[str] = []
    summary: Optional[str] = None
    selfManagement: Optional[SelfManagementSchema] = None
    symptomAnalysis: Optional[SymptomAnalysisSchema] = None
    recommendations: List[str] = []
    formattedText: Optional[str] = None
