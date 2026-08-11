import json
import logging
from typing import Any, Dict, List, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.schemas.ai import (
    AiAnalysisResultSchema,
    BehaviorInsightSchema,
    ComplicationPredictionSchema,
    ConfidenceSchema,
    SelfManagementSchema,
    SymptomAnalysisSchema,
    SymptomInsightSchema,
    VitalSignInsightSchema,
)

logger = logging.getLogger(__name__)

_genai_module = None


def _get_genai():
    """Lazy-load google.generativeai to avoid import failures blocking backend startup."""
    global _genai_module
    if _genai_module is None:
        try:
            import google.generativeai as genai
            _genai_module = genai
        except Exception as e:
            logger.warning(f"google.generativeai not available: {e}")
            _genai_module = False
    return _genai_module if _genai_module is not False else None

SYSTEM_INSTRUCTION = """
You are an explanation engine for a Type 2 Diabetes self-management support app.
Explain the patient's current indicators and risk using ONLY the supplied data.
Do not diagnose diseases or prescribe medications.
When a point suggests clinical review (e.g., possible complications, concerning symptoms, abnormal values), clearly say the user should consult a clinician.
Return ONLY valid JSON with this schema:
{
  "confidence": {
    "level": "High|Moderate|Low",
    "reason": "Short reason based on data completeness/recency",
    "dataGaps": ["missing metric 1", "missing metric 2"]
  },
  "cdriScore": 0.0,
  "riskClassification": "Low|Moderate|High",
  "contributingFactors": ["factor 1", "factor 2"],
  "summary": "Brief supportive explanation for the patient",
  "selfManagement": {
    "vitalSigns": [
      { "metric": "Blood Pressure|Fasting Glucose|Random Glucose|HbA1c|BMI|Heart Rate|Other", "valueLabel": "value with unit", "status": "high|low|poor|good|unknown", "guidance": "what this means and what to do" }
    ],
    "behaviors": [
      { "area": "diet|exercise|medicationAdherence", "status": "good|needsImprovement", "guidance": "what to maintain or improve" }
    ]
  },
  "symptomAnalysis": {
    "symptoms": [
      { "symptom": "name", "status": "good|concerning", "guidance": "why it might happen and how to respond", "linkedBehavior": "diet|exercise|medicationAdherence|other|optional" }
    ],
    "complicationPredictions": [
      { "area": "kidney|retinopathy|cardiovascular|other", "riskLevel": "Low|Moderate|High", "insight": "insight + why", "requiresClinicianReview": true }
    ]
  },
  "recommendations": ["optional short tips (non-clinical)"]
}
Keep language simple, supportive, and non-alarming.
Be confident and specific when the advice is generic self-management guidance.
Use explicit cause/effect patterns:
- "This is good because ... Maintain by ..."
- "This is worse because ... Improve by ..."
- "These symptoms are likely due to ... Reduce by ..."
Only mention clinician/clinic when the action should be clinician-approved, or when the situation is concerning/unclear.
"""

FALLBACK_MODELS = [
    "gemini-3.6-flash",
    "gemini-2.5-pro",
    "gemini-3.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]


class GeminiAiService:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.GEMINI_API_KEY
        self.genai = _get_genai()
        if self.api_key and self.genai:
            self.genai.configure(api_key=self.api_key.strip())

    def _resolve_models(self) -> List[str]:
        configured = settings.GEMINI_MODEL.strip() if settings.GEMINI_MODEL else ""
        models = []
        if configured:
            models.append(configured)
        for m in FALLBACK_MODELS:
            if m not in models:
                models.append(m)
        return models

    async def analyze(self, payload: Dict[str, Any]) -> AiAnalysisResultSchema:
        if not self.api_key:
            logger.warning("GEMINI_API_KEY is not configured.")
            return self._build_fallback_result("GEMINI_API_KEY is not set.")
        if not self.genai:
            logger.warning("google.generativeai module not available.")
            return self._build_fallback_result("google.generativeai module is not installed correctly.")

        models = self._resolve_models()
        last_error = None

        prompt = f"{SYSTEM_INSTRUCTION}\n\nPatient data:\n{json.dumps(payload, indent=2)}"

        for model_name in models:
            try:
                logger.info(f"Invoking Gemini model: {model_name}")
                model = self.genai.GenerativeModel(model_name=model_name)
                response = model.generate_content(
                    prompt,
                    generation_config=self.genai.types.GenerationConfig(
                        temperature=0.3,
                    ),
                )

                response_text = response.text
                if not response_text or not response_text.strip():
                    continue

                parsed_json = self._parse_json_response(response_text)
                return self._format_result(parsed_json, model_name=model_name, raw_text=response_text)

            except Exception as e:
                logger.warning(f"Gemini model {model_name} failed: {e}")
                last_error = e
                continue

        logger.error(f"All Gemini models failed. Last error: {last_error}")
        return self._build_fallback_result(f"AI recommendations generation failed: {last_error}")

    def _parse_json_response(self, text: str) -> Dict[str, Any]:
        try:
            return json.loads(text)
        except Exception:
            start = text.find("{")
            end = text.rfind("}")
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(text[start : end + 1])
                except Exception:
                    pass
            return {"summary": text.strip(), "recommendations": [text.strip()]}

    def _format_result(
        self, data: Dict[str, Any], model_name: str, raw_text: str
    ) -> AiAnalysisResultSchema:
        try:
            confidence_data = data.get("confidence")
            confidence = ConfidenceSchema(**confidence_data) if isinstance(confidence_data, dict) else None

            self_mgmt_data = data.get("selfManagement")
            self_mgmt = None
            if isinstance(self_mgmt_data, dict):
                vitals = [VitalSignInsightSchema(**v) for v in self_mgmt_data.get("vitalSigns", []) if isinstance(v, dict)]
                behaviors = [BehaviorInsightSchema(**b) for b in self_mgmt_data.get("behaviors", []) if isinstance(b, dict)]
                self_mgmt = SelfManagementSchema(vitalSigns=vitals, behaviors=behaviors)

            symptom_data = data.get("symptomAnalysis")
            symptom_analysis = None
            if isinstance(symptom_data, dict):
                symptoms = [SymptomInsightSchema(**s) for s in symptom_data.get("symptoms", []) if isinstance(s, dict)]
                complications = [
                    ComplicationPredictionSchema(**c) for c in symptom_data.get("complicationPredictions", []) if isinstance(c, dict)
                ]
                symptom_analysis = SymptomAnalysisSchema(symptoms=symptoms, complicationPredictions=complications)

            formatted_text = self._build_formatted_text(data, self_mgmt, symptom_analysis, confidence)

            return AiAnalysisResultSchema(
                provider="gemini",
                model=model_name,
                confidence=confidence,
                cdriScore=data.get("cdriScore"),
                riskClassification=data.get("riskClassification"),
                contributingFactors=data.get("contributingFactors", []),
                summary=data.get("summary"),
                selfManagement=self_mgmt,
                symptomAnalysis=symptom_analysis,
                recommendations=data.get("recommendations", []),
                formattedText=formatted_text,
            )
        except Exception as e:
            logger.error(f"Error formatting AI result: {e}")
            return AiAnalysisResultSchema(
                provider="gemini",
                model=model_name,
                summary=raw_text.strip(),
                recommendations=[raw_text.strip()],
                formattedText=raw_text.strip(),
            )

    def _build_formatted_text(
        self,
        data: Dict[str, Any],
        self_mgmt: Optional[SelfManagementSchema],
        symptom_analysis: Optional[SymptomAnalysisSchema],
        confidence: Optional[ConfidenceSchema],
    ) -> str:
        lines = []
        cdri = data.get("cdriScore")
        risk = data.get("riskClassification")
        if cdri is not None or risk:
            lines.append("Overall Health Assessment:")
            if cdri is not None:
                lines.append(f"- Composite score (CDRI): {cdri}")
            if risk:
                lines.append(f"- Risk level: {risk}")
            lines.append("")

        if confidence:
            lines.append("Confidence:")
            if confidence.level:
                lines.append(f"- Level: {confidence.level}")
            if confidence.reason:
                lines.append(f"- Reason: {confidence.reason}")
            if confidence.dataGaps:
                lines.append(f"- Data gaps: {', '.join(confidence.dataGaps)}")
            lines.append("")

        summary = data.get("summary")
        if summary:
            lines.append(summary)
            lines.append("")

        factors = data.get("contributingFactors", [])
        if factors:
            lines.append("Complication Risk:")
            for f in factors:
                lines.append(f"- {f}")
            lines.append("")

        if self_mgmt:
            lines.append("Self Management Tips:")
            for v in self_mgmt.vitalSigns:
                lines.append(f"- {v.metric} ({v.valueLabel}) [{v.status}]: {v.guidance}")
            for b in self_mgmt.behaviors:
                lines.append(f"- {b.area} [{b.status}]: {b.guidance}")
            lines.append("")

        if symptom_analysis:
            lines.append("Symptoms Analysis:")
            for s in symptom_analysis.symptoms:
                lines.append(f"- {s.symptom} [{s.status}]: {s.guidance}")
            for c in symptom_analysis.complicationPredictions:
                clin = " Consult a clinician." if c.requiresClinicianReview else ""
                lines.append(f"- {c.area} ({c.riskLevel}): {c.insight}{clin}")
            lines.append("")

        recs = data.get("recommendations", [])
        if recs:
            lines.append("Actionable Steps:")
            for r in recs:
                lines.append(f"- {r}")

        return "\n".join(lines).strip()

    def _build_fallback_result(self, message: str) -> AiAnalysisResultSchema:
        return AiAnalysisResultSchema(
            provider="backend",
            summary=message,
            recommendations=[message],
            formattedText=message,
        )
