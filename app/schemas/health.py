import math
from datetime import date, datetime, time
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _check_finite(value: Optional[float], field_name: str) -> Optional[float]:
    if value is not None and not math.isfinite(value):
        raise ValueError(f"{field_name} must be a finite number")
    return value


# --- Blood Sugar ---
class BloodSugarCreate(BaseModel):
    record_uuid: Optional[str] = Field(default=None, max_length=64)
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    blood_sugar_level: float = Field(..., alias="level", gt=0, le=1000)
    blood_measurement_unit: Optional[str] = Field(
        default="mg/dL", alias="unit", max_length=20
    )
    blood_measurement_context: Optional[str] = Field(
        default=None, alias="meal_relation", max_length=100
    )
    type_measurement: Optional[str] = Field(default=None, max_length=100)
    date_taken_on: Optional[date] = None
    time_taken_on: Optional[time] = None
    blood_measurement_time: Optional[str] = Field(default=None, max_length=64)
    note: Optional[str] = Field(default=None, alias="notes", max_length=1000)

    @field_validator("blood_sugar_level")
    @classmethod
    def _finite_level(cls, v: float) -> float:
        return _check_finite(v, "level")  # type: ignore[return-value]

    @field_validator("blood_measurement_unit")
    @classmethod
    def _validate_unit(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return "mg/dL"
        normalized = v.strip()
        allowed = {"mg/dL", "mmol/L", "%"}
        if normalized not in allowed:
            raise ValueError(f"unit must be one of {sorted(allowed)}")
        return normalized

    model_config = ConfigDict(populate_by_name=True)


class BloodSugarResponse(BaseModel):
    id: int
    record_uuid: str
    local_id: Optional[int] = None
    user_id: int
    type_measurement: Optional[str] = None
    meal_relation: Optional[str] = None
    level: float
    unit: Optional[str] = None
    date_taken_on: Optional[date] = None
    time_taken_on: Optional[time] = None
    note: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Blood Pressure ---
class BloodPressureCreate(BaseModel):
    record_uuid: Optional[str] = Field(default=None, max_length=64)
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    systolic: int = Field(..., ge=40, le=300)
    diastolic: int = Field(..., ge=20, le=200)
    pulse: Optional[int] = Field(default=None, ge=20, le=260)
    date_taken_on: Optional[date] = None
    time_taken_on: Optional[time] = None
    blood_pressure_time: Optional[str] = Field(default=None, max_length=64)
    note: Optional[str] = Field(default=None, max_length=1000)

    @model_validator(mode="after")
    def _validate_bp_order(self) -> "BloodPressureCreate":
        if self.diastolic >= self.systolic:
            raise ValueError("diastolic blood pressure must be less than systolic")
        return self

    model_config = ConfigDict(populate_by_name=True)


class BloodPressureResponse(BaseModel):
    id: int
    record_uuid: str
    local_id: Optional[int] = None
    user_id: int
    systolic: int
    diastolic: int
    pulse: Optional[int] = None
    date_taken_on: Optional[date] = None
    time_taken_on: Optional[time] = None
    note: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Food Intake ---
class FoodIntakeCreate(BaseModel):
    record_uuid: Optional[str] = Field(default=None, max_length=64)
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    food_description: str = Field(..., min_length=1, max_length=1000)
    quantity: Optional[int] = Field(default=None, ge=1, le=1000)
    calories: Optional[int] = Field(default=None, ge=0, le=20000)
    meal_type: Optional[str] = Field(default=None, max_length=50)
    portion_size: Optional[str] = Field(default=None, max_length=50)
    intake_date: date
    intake_time: Optional[time] = None
    note: Optional[str] = Field(default=None, max_length=1000)


class FoodIntakeResponse(BaseModel):
    id: int
    record_uuid: str
    local_id: Optional[int] = None
    user_id: int
    food_description: str
    quantity: Optional[int] = None
    calories: Optional[int] = None
    meal_type: Optional[str] = None
    portion_size: Optional[str] = None
    intake_date: date
    intake_time: Optional[time] = None
    note: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Physical Activity ---
class PhysicalActivityCreate(BaseModel):
    record_uuid: Optional[str] = Field(default=None, max_length=64)
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    exercise_type: str = Field(..., min_length=1, max_length=100)
    intensity_level: Optional[str] = Field(default=None, max_length=50)
    duration_minutes: int = Field(..., ge=1, le=1440)
    exercise_time: time
    calories_burned: Optional[int] = Field(default=None, ge=0, le=15000)
    exercise_date: date
    note: Optional[str] = Field(default=None, max_length=1000)


class PhysicalActivityResponse(BaseModel):
    id: int
    record_uuid: str
    local_id: Optional[int] = None
    user_id: int
    exercise_type: str
    intensity_level: Optional[str] = None
    duration_minutes: int
    exercise_time: time
    calories_burned: Optional[int] = None
    exercise_date: date
    note: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Medication Prescription ---
class MedicationPrescriptionCreate(BaseModel):
    prescription_uuid: Optional[str] = Field(default=None, max_length=64)
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    medication_name: str = Field(..., min_length=1, max_length=255)
    medication_type: str = Field(..., min_length=1, max_length=100)
    dosage: str = Field(..., min_length=1, max_length=100)
    frequency: int = Field(..., ge=1, le=24)
    note: Optional[str] = Field(default=None, max_length=1000)
    active: bool = True


class MedicationPrescriptionResponse(BaseModel):
    id: int
    prescription_uuid: str
    local_id: Optional[int] = None
    user_id: int
    medication_name: str
    medication_type: str
    dosage: str
    frequency: int
    note: Optional[str] = None
    active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Medication Intake ---
class MedicationIntakeCreate(BaseModel):
    intake_uuid: Optional[str] = Field(default=None, max_length=64)
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    medication_id: Optional[int] = None
    local_medication_id: Optional[int] = None
    prescription_uuid: Optional[str] = Field(default=None, max_length=64)
    dosage_taken: str = Field(..., min_length=1, max_length=100)
    session: str = Field(..., min_length=1, max_length=50)
    intake_date: date
    intake_time: time
    note: Optional[str] = Field(default=None, max_length=1000)


class MedicationIntakeResponse(BaseModel):
    id: int
    intake_uuid: str
    local_id: Optional[int] = None
    user_id: int
    medication_id: Optional[int] = None
    dosage_taken: str
    session: str
    intake_date: date
    intake_time: time
    note: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Body Measurements ---
class BodyMeasurementCreate(BaseModel):
    measurement_uuid: Optional[str] = Field(default=None, max_length=64)
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    height_cm: float = Field(..., ge=40.0, le=260.0)
    weight_kg: float = Field(..., ge=10.0, le=400.0)
    bmi: Optional[float] = Field(default=None, ge=5.0, le=120.0)
    measurement_date: date
    measurement_time: time
    note: Optional[str] = Field(default=None, max_length=1000)

    @field_validator("height_cm", "weight_kg", "bmi")
    @classmethod
    def _finite_body(cls, v: Optional[float]) -> Optional[float]:
        return _check_finite(v, "body_measurement")


class BodyMeasurementResponse(BaseModel):
    id: int
    measurement_uuid: str
    local_id: Optional[int] = None
    user_id: int
    height_cm: float
    weight_kg: float
    bmi: float
    measurement_date: date
    measurement_time: time
    note: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Symptoms ---
class SymptomCreate(BaseModel):
    symptom_uuid: Optional[str] = Field(default=None, max_length=64)
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    symptom_name: str = Field(..., min_length=1, max_length=255)
    severity: Optional[int] = Field(default=None, ge=1, le=5)
    note: Optional[str] = Field(default=None, max_length=1000)
    recorded_date: Optional[date] = None
    recorded_time: Optional[time] = None


class SymptomResponse(BaseModel):
    id: int
    symptom_uuid: str
    local_id: Optional[int] = None
    user_id: int
    symptom_name: str
    severity: Optional[int] = None
    note: Optional[str] = None
    recorded_date: Optional[date] = None
    recorded_time: Optional[time] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# --- Sync Payload & Response ---
class SyncPayload(BaseModel):
    user_id: Optional[int] = None  # Ignored in favor of authenticated JWT user
    last_synced_at: Optional[datetime] = None
    blood_sugar: List[Dict[str, Any]] = Field(default_factory=list, max_length=1000)
    blood_pressure: List[Dict[str, Any]] = Field(default_factory=list, max_length=1000)
    food_intake: List[Dict[str, Any]] = Field(default_factory=list, max_length=1000)
    exercises: List[Dict[str, Any]] = Field(default_factory=list, max_length=1000)
    physical_activity: List[Dict[str, Any]] = Field(default_factory=list, max_length=1000)
    medication_prescriptions: List[Dict[str, Any]] = Field(default_factory=list, max_length=500)
    medication_dosages: List[Dict[str, Any]] = Field(default_factory=list, max_length=1000)
    medication_intake: List[Dict[str, Any]] = Field(default_factory=list, max_length=1000)
    body_measurements: List[Dict[str, Any]] = Field(default_factory=list, max_length=500)
    symptoms: List[Dict[str, Any]] = Field(default_factory=list, max_length=1000)


class SyncResponse(BaseModel):
    success: bool = True
    server_timestamp: Optional[str] = None
    synced_ids: Dict[str, List[int]] = Field(default_factory=dict)
    synced_uuids: Dict[str, List[str]] = Field(default_factory=dict)
    deleted_ids: Dict[str, List[int]] = Field(default_factory=dict)
    rejected: Dict[str, List[Dict[str, Any]]] = Field(default_factory=dict)
    server_data: Dict[str, List[Dict[str, Any]]] = Field(default_factory=dict)
