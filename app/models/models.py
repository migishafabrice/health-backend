import uuid
from datetime import date, datetime, time, timezone
from typing import List, Optional

from sqlalchemy import (
    BIGINT,
    BOOLEAN,
    DATE,
    INT,
    NUMERIC,
    TEXT,
    TIME,
    VARCHAR,
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import settings
from app.core.db import Base


class Profile(Base):
    __tablename__ = "profiles"
    __table_args__ = {"schema": settings.DB_SCHEMA}

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    user_uuid: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, nullable=False
    )
    username: Mapped[str] = mapped_column(VARCHAR(255), unique=True, nullable=False, index=True)
    nickname: Mapped[Optional[str]] = mapped_column(VARCHAR(255), nullable=True)
    password: Mapped[str] = mapped_column(VARCHAR(255), nullable=False)
    function: Mapped[Optional[str]] = mapped_column(VARCHAR(100), nullable=True)
    address: Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    dob: Mapped[Optional[date]] = mapped_column(DATE, nullable=True)
    sex: Mapped[Optional[str]] = mapped_column(VARCHAR(20), nullable=True)
    first_diagnosis_date: Mapped[Optional[date]] = mapped_column(DATE, nullable=True)
    smoking_status: Mapped[Optional[str]] = mapped_column(VARCHAR(50), nullable=True)
    alcohol_consumption: Mapped[Optional[str]] = mapped_column(VARCHAR(50), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    # Relationships
    blood_pressures: Mapped[List["BloodPressure"]] = relationship(
        "BloodPressure", back_populates="user", cascade="all, delete-orphan"
    )
    blood_sugars: Mapped[List["BloodSugar"]] = relationship(
        "BloodSugar", back_populates="user", cascade="all, delete-orphan"
    )
    food_intakes: Mapped[List["FoodIntake"]] = relationship(
        "FoodIntake", back_populates="user", cascade="all, delete-orphan"
    )
    physical_activities: Mapped[List["PhysicalActivity"]] = relationship(
        "PhysicalActivity", back_populates="user", cascade="all, delete-orphan"
    )
    medication_prescriptions: Mapped[List["MedicationPrescription"]] = relationship(
        "MedicationPrescription", back_populates="user", cascade="all, delete-orphan"
    )
    medication_intakes: Mapped[List["MedicationIntake"]] = relationship(
        "MedicationIntake", back_populates="user", cascade="all, delete-orphan"
    )
    appointments: Mapped[List["Appointment"]] = relationship(
        "Appointment", back_populates="user", cascade="all, delete-orphan"
    )
    body_measurements: Mapped[List["BodyMeasurement"]] = relationship(
        "BodyMeasurement", back_populates="user", cascade="all, delete-orphan"
    )
    symptoms: Mapped[List["Symptom"]] = relationship(
        "Symptom", back_populates="user", cascade="all, delete-orphan"
    )


class BloodPressure(Base):
    __tablename__ = "bloodpressure"
    __table_args__ = {"schema": settings.DB_SCHEMA}

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    record_uuid: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, nullable=False
    )
    local_id: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    user_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey(f"{settings.DB_SCHEMA}.profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    systolic: Mapped[int] = mapped_column(INT, nullable=False)
    diastolic: Mapped[int] = mapped_column(INT, nullable=False)
    pulse: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    note: Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    date_taken_on: Mapped[Optional[date]] = mapped_column(DATE, nullable=True)
    time_taken_on: Mapped[Optional[time]] = mapped_column(TIME, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["Profile"] = relationship("Profile", back_populates="blood_pressures")


class BloodSugar(Base):
    __tablename__ = "bloodsugar"
    __table_args__ = {"schema": settings.DB_SCHEMA}

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    record_uuid: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, nullable=False
    )
    local_id: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    user_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey(f"{settings.DB_SCHEMA}.profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type_measurement: Mapped[Optional[str]] = mapped_column(VARCHAR(100), nullable=True)
    meal_relation: Mapped[Optional[str]] = mapped_column(VARCHAR(100), nullable=True)
    level: Mapped[float] = mapped_column(NUMERIC(6, 2), nullable=False)
    unit: Mapped[Optional[str]] = mapped_column(VARCHAR(20), nullable=True)
    date_taken_on: Mapped[Optional[date]] = mapped_column(DATE, nullable=True)
    time_taken_on: Mapped[Optional[time]] = mapped_column(TIME, nullable=True)
    note: Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["Profile"] = relationship("Profile", back_populates="blood_sugars")


class FoodIntake(Base):
    __tablename__ = "food_intake"
    __table_args__ = {"schema": settings.DB_SCHEMA}

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    record_uuid: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, nullable=False
    )
    local_id: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    user_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey(f"{settings.DB_SCHEMA}.profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    food_description: Mapped[str] = mapped_column(TEXT, nullable=False)
    quantity: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    calories: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    meal_type: Mapped[Optional[str]] = mapped_column(VARCHAR(50), nullable=True)
    intake_date: Mapped[date] = mapped_column(DATE, nullable=False)
    intake_time: Mapped[Optional[time]] = mapped_column(TIME, nullable=True)
    note: Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["Profile"] = relationship("Profile", back_populates="food_intakes")


class PhysicalActivity(Base):
    __tablename__ = "physical_activity"
    __table_args__ = {"schema": settings.DB_SCHEMA}

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    record_uuid: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, nullable=False
    )
    local_id: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    user_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey(f"{settings.DB_SCHEMA}.profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    exercise_type: Mapped[str] = mapped_column(VARCHAR(100), nullable=False)
    intensity_level: Mapped[Optional[str]] = mapped_column(VARCHAR(50), nullable=True)
    duration_minutes: Mapped[int] = mapped_column(INT, nullable=False)
    exercise_time: Mapped[time] = mapped_column(TIME, nullable=False)
    calories_burned: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    exercise_date: Mapped[date] = mapped_column(DATE, nullable=False)
    note: Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["Profile"] = relationship("Profile", back_populates="physical_activities")


class MedicationPrescription(Base):
    __tablename__ = "medication_prescriptions"
    __table_args__ = {"schema": settings.DB_SCHEMA}

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    prescription_uuid: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, nullable=False
    )
    local_id: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    user_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey(f"{settings.DB_SCHEMA}.profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    medication_name: Mapped[str] = mapped_column(VARCHAR(255), nullable=False)
    medication_type: Mapped[str] = mapped_column(VARCHAR(100), nullable=False)
    dosage: Mapped[str] = mapped_column(VARCHAR(100), nullable=False)
    frequency: Mapped[int] = mapped_column(INT, nullable=False)
    note: Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    active: Mapped[bool] = mapped_column(BOOLEAN, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["Profile"] = relationship("Profile", back_populates="medication_prescriptions")
    intakes: Mapped[List["MedicationIntake"]] = relationship(
        "MedicationIntake", back_populates="prescription"
    )


class MedicationIntake(Base):
    __tablename__ = "medication_intake"
    __table_args__ = {"schema": settings.DB_SCHEMA}

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    intake_uuid: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, nullable=False
    )
    local_id: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    user_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey(f"{settings.DB_SCHEMA}.profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    medication_id: Mapped[Optional[int]] = mapped_column(
        BIGINT, ForeignKey(f"{settings.DB_SCHEMA}.medication_prescriptions.id", ondelete="SET NULL"), nullable=True
    )
    local_medication_id: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    dosage_taken: Mapped[str] = mapped_column(VARCHAR(100), nullable=False)
    session: Mapped[str] = mapped_column(VARCHAR(50), nullable=False)
    intake_date: Mapped[date] = mapped_column(DATE, nullable=False)
    intake_time: Mapped[time] = mapped_column(TIME, nullable=False)
    note: Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["Profile"] = relationship("Profile", back_populates="medication_intakes")
    prescription: Mapped[Optional["MedicationPrescription"]] = relationship(
        "MedicationPrescription", back_populates="intakes"
    )


class Appointment(Base):
    __tablename__ = "appointments"
    __table_args__ = {"schema": settings.DB_SCHEMA}

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    appointment_uuid: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, nullable=False
    )
    local_id: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    user_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey(f"{settings.DB_SCHEMA}.profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    appointment_with: Mapped[str] = mapped_column(VARCHAR(255), nullable=False)
    appointment_type: Mapped[str] = mapped_column(VARCHAR(100), nullable=False)
    appointment_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    appointment_status: Mapped[str] = mapped_column(VARCHAR(50), nullable=False)
    appointment_outcome: Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["Profile"] = relationship("Profile", back_populates="appointments")


class BodyMeasurement(Base):
    __tablename__ = "body_measurements"
    __table_args__ = {"schema": settings.DB_SCHEMA}

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    measurement_uuid: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, nullable=False
    )
    local_id: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    user_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey(f"{settings.DB_SCHEMA}.profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    height_cm: Mapped[float] = mapped_column(NUMERIC(5, 2), nullable=False)
    weight_kg: Mapped[float] = mapped_column(NUMERIC(5, 2), nullable=False)
    bmi: Mapped[float] = mapped_column(NUMERIC(4, 2), nullable=False)
    measurement_date: Mapped[date] = mapped_column(DATE, nullable=False)
    measurement_time: Mapped[time] = mapped_column(TIME, nullable=False)
    note: Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["Profile"] = relationship("Profile", back_populates="body_measurements")


class Symptom(Base):
    __tablename__ = "symptoms"
    __table_args__ = {"schema": settings.DB_SCHEMA}

    id: Mapped[int] = mapped_column(BIGINT, primary_key=True, autoincrement=True)
    symptom_uuid: Mapped[str] = mapped_column(
        String(36), default=lambda: str(uuid.uuid4()), unique=True, nullable=False
    )
    local_id: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    user_id: Mapped[int] = mapped_column(
        BIGINT, ForeignKey(f"{settings.DB_SCHEMA}.profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    symptom_name: Mapped[str] = mapped_column(VARCHAR(255), nullable=False)
    severity: Mapped[Optional[int]] = mapped_column(INT, nullable=True)
    note: Mapped[Optional[str]] = mapped_column(TEXT, nullable=True)
    recorded_date: Mapped[Optional[date]] = mapped_column(DATE, nullable=True)
    recorded_time: Mapped[Optional[time]] = mapped_column(TIME, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)

    user: Mapped["Profile"] = relationship("Profile", back_populates="symptoms")
