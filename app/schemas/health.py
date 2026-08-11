from datetime import date, datetime, time
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# --- Blood Sugar ---
class BloodSugarCreate(BaseModel):
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    blood_sugar_level: float = Field(..., alias="level")
    blood_measurement_unit: Optional[str] = Field(default="mg/dL", alias="unit")
    blood_measurement_context: Optional[str] = Field(default=None, alias="meal_relation")
    type_measurement: Optional[str] = None
    date_taken_on: Optional[date] = None
    time_taken_on: Optional[time] = None
    blood_measurement_time: Optional[str] = None
    note: Optional[str] = Field(default=None, alias="notes")

    class Config:
        populate_by_name = True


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

    class Config:
        from_attributes = True


# --- Blood Pressure ---
class BloodPressureCreate(BaseModel):
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    systolic: int
    diastolic: int
    pulse: Optional[int] = None
    date_taken_on: Optional[date] = None
    time_taken_on: Optional[time] = None
    blood_pressure_time: Optional[str] = None
    note: Optional[str] = None

    class Config:
        populate_by_name = True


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

    class Config:
        from_attributes = True


# --- Food Intake ---
class FoodIntakeCreate(BaseModel):
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    food_description: str
    quantity: Optional[int] = None
    calories: Optional[int] = None
    meal_type: Optional[str] = None
    intake_date: date
    intake_time: Optional[time] = None
    note: Optional[str] = None


class FoodIntakeResponse(BaseModel):
    id: int
    record_uuid: str
    local_id: Optional[int] = None
    user_id: int
    food_description: str
    quantity: Optional[int] = None
    calories: Optional[int] = None
    meal_type: Optional[str] = None
    intake_date: date
    intake_time: Optional[time] = None
    note: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# --- Physical Activity ---
class PhysicalActivityCreate(BaseModel):
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    exercise_type: str
    intensity_level: Optional[str] = None
    duration_minutes: int
    exercise_time: time
    calories_burned: Optional[int] = None
    exercise_date: date
    note: Optional[str] = None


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

    class Config:
        from_attributes = True


# --- Medication Prescription ---
class MedicationPrescriptionCreate(BaseModel):
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    medication_name: str
    medication_type: str
    dosage: str
    frequency: int
    note: Optional[str] = None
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

    class Config:
        from_attributes = True


# --- Medication Intake ---
class MedicationIntakeCreate(BaseModel):
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    medication_id: Optional[int] = None
    local_medication_id: Optional[int] = None
    dosage_taken: str
    session: str
    intake_date: date
    intake_time: time
    note: Optional[str] = None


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

    class Config:
        from_attributes = True


# --- Appointments ---
class AppointmentCreate(BaseModel):
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    appointment_with: str
    appointment_type: str
    appointment_date: datetime
    appointment_status: str
    appointment_outcome: Optional[str] = None


class AppointmentResponse(BaseModel):
    id: int
    appointment_uuid: str
    local_id: Optional[int] = None
    user_id: int
    appointment_with: str
    appointment_type: str
    appointment_date: datetime
    appointment_status: str
    appointment_outcome: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


# --- Body Measurements ---
class BodyMeasurementCreate(BaseModel):
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    height_cm: float
    weight_kg: float
    bmi: Optional[float] = None
    measurement_date: date
    measurement_time: time
    note: Optional[str] = None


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

    class Config:
        from_attributes = True


# --- Symptoms ---
class SymptomCreate(BaseModel):
    local_id: Optional[int] = None
    user_id: Optional[int] = None
    symptom_name: str
    severity: Optional[int] = None
    note: Optional[str] = None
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

    class Config:
        from_attributes = True


# --- Sync Payload & Response ---
class SyncPayload(BaseModel):
    user_id: int
    blood_sugar: List[Dict[str, Any]] = []
    blood_pressure: List[Dict[str, Any]] = []
    food_intake: List[Dict[str, Any]] = []
    exercises: List[Dict[str, Any]] = []
    medication_prescriptions: List[Dict[str, Any]] = []
    medication_dosages: List[Dict[str, Any]] = []
    appointments: List[Dict[str, Any]] = []
    body_measurements: List[Dict[str, Any]] = []
    symptoms: List[Dict[str, Any]] = []


class SyncResponse(BaseModel):
    success: bool = True
    synced_ids: Dict[str, List[int]] = {}
    server_data: Dict[str, List[Dict[str, Any]]] = {}
