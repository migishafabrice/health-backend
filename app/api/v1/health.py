from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.models.models import (
    BloodPressure,
    BloodSugar,
    FoodIntake,
    PhysicalActivity,
    MedicationPrescription,
    MedicationIntake,
    Appointment,
    BodyMeasurement,
    Symptom,
)
from app.schemas.health import (
    BloodPressureCreate,
    BloodPressureResponse,
    BloodSugarCreate,
    BloodSugarResponse,
    FoodIntakeCreate,
    FoodIntakeResponse,
    PhysicalActivityCreate,
    PhysicalActivityResponse,
    MedicationPrescriptionCreate,
    MedicationPrescriptionResponse,
    MedicationIntakeCreate,
    MedicationIntakeResponse,
    AppointmentCreate,
    AppointmentResponse,
    BodyMeasurementCreate,
    BodyMeasurementResponse,
    SymptomCreate,
    SymptomResponse,
)

router = APIRouter()


# --- BLOOD SUGAR ---
@router.post("/blood-sugar", response_model=BloodSugarResponse, status_code=status.HTTP_201_CREATED)
async def create_blood_sugar(
    record: BloodSugarCreate,
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    bs = BloodSugar(
        local_id=record.local_id,
        user_id=user_id,
        level=record.blood_sugar_level,
        unit=record.blood_measurement_unit,
        meal_relation=record.blood_measurement_context,
        type_measurement=record.type_measurement,
        date_taken_on=record.date_taken_on,
        time_taken_on=record.time_taken_on,
        note=record.note,
    )
    db.add(bs)
    await db.commit()
    await db.refresh(bs)
    return bs


@router.get("/blood-sugar/{user_id}", response_model=List[BloodSugarResponse])
async def get_blood_sugar_for_user(
    user_id: int,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(BloodSugar).where(BloodSugar.user_id == user_id).order_by(BloodSugar.created_at.desc()).limit(limit)
    )
    return result.scalars().all()


@router.get("/blood-sugar/record/{record_id}", response_model=BloodSugarResponse)
async def get_blood_sugar_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(BloodSugar).where(BloodSugar.id == record_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Blood sugar record not found")
    return item


@router.put("/blood-sugar/{record_id}", response_model=BloodSugarResponse)
async def update_blood_sugar(
    record_id: int,
    record: BloodSugarCreate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(BloodSugar).where(BloodSugar.id == record_id))
    bs = result.scalars().first()
    if not bs:
        raise HTTPException(status_code=404, detail="Blood sugar record not found")
    bs.level = record.blood_sugar_level
    bs.unit = record.blood_measurement_unit
    bs.meal_relation = record.blood_measurement_context
    bs.type_measurement = record.type_measurement
    bs.date_taken_on = record.date_taken_on
    bs.time_taken_on = record.time_taken_on
    bs.note = record.note
    await db.commit()
    await db.refresh(bs)
    return bs


@router.delete("/blood-sugar/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_blood_sugar(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(BloodSugar).where(BloodSugar.id == record_id))
    bs = result.scalars().first()
    if not bs:
        raise HTTPException(status_code=404, detail="Blood sugar record not found")
    await db.delete(bs)
    await db.commit()


# --- BLOOD PRESSURE ---
@router.post("/blood-pressure", response_model=BloodPressureResponse, status_code=status.HTTP_201_CREATED)
async def create_blood_pressure(
    record: BloodPressureCreate,
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    bp = BloodPressure(
        local_id=record.local_id,
        user_id=user_id,
        systolic=record.systolic,
        diastolic=record.diastolic,
        pulse=record.pulse,
        date_taken_on=record.date_taken_on,
        time_taken_on=record.time_taken_on,
        note=record.note,
    )
    db.add(bp)
    await db.commit()
    await db.refresh(bp)
    return bp


@router.get("/blood-pressure/{user_id}", response_model=List[BloodPressureResponse])
async def get_blood_pressure_for_user(
    user_id: int,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(BloodPressure).where(BloodPressure.user_id == user_id).order_by(BloodPressure.created_at.desc()).limit(limit)
    )
    return result.scalars().all()


@router.get("/blood-pressure/record/{record_id}", response_model=BloodPressureResponse)
async def get_blood_pressure_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(BloodPressure).where(BloodPressure.id == record_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Blood pressure record not found")
    return item


@router.put("/blood-pressure/{record_id}", response_model=BloodPressureResponse)
async def update_blood_pressure(
    record_id: int,
    record: BloodPressureCreate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(BloodPressure).where(BloodPressure.id == record_id))
    bp = result.scalars().first()
    if not bp:
        raise HTTPException(status_code=404, detail="Blood pressure record not found")
    bp.systolic = record.systolic
    bp.diastolic = record.diastolic
    bp.pulse = record.pulse
    bp.date_taken_on = record.date_taken_on
    bp.time_taken_on = record.time_taken_on
    bp.note = record.note
    await db.commit()
    await db.refresh(bp)
    return bp


@router.delete("/blood-pressure/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_blood_pressure(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(BloodPressure).where(BloodPressure.id == record_id))
    bp = result.scalars().first()
    if not bp:
        raise HTTPException(status_code=404, detail="Blood pressure record not found")
    await db.delete(bp)
    await db.commit()


# --- FOOD INTAKE ---
@router.post("/food-intake", response_model=FoodIntakeResponse, status_code=status.HTTP_201_CREATED)
async def create_food_intake(
    record: FoodIntakeCreate,
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    fi = FoodIntake(
        local_id=record.local_id,
        user_id=user_id,
        food_description=record.food_description,
        quantity=record.quantity,
        calories=record.calories,
        meal_type=record.meal_type,
        intake_date=record.intake_date,
        intake_time=record.intake_time,
        note=record.note,
    )
    db.add(fi)
    await db.commit()
    await db.refresh(fi)
    return fi


@router.get("/food-intake/{user_id}", response_model=List[FoodIntakeResponse])
async def get_food_intake_for_user(
    user_id: int,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(FoodIntake).where(FoodIntake.user_id == user_id).order_by(FoodIntake.created_at.desc()).limit(limit)
    )
    return result.scalars().all()


@router.get("/food-intake/record/{record_id}", response_model=FoodIntakeResponse)
async def get_food_intake_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(FoodIntake).where(FoodIntake.id == record_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Food intake record not found")
    return item


@router.put("/food-intake/{record_id}", response_model=FoodIntakeResponse)
async def update_food_intake(
    record_id: int,
    record: FoodIntakeCreate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(FoodIntake).where(FoodIntake.id == record_id))
    fi = result.scalars().first()
    if not fi:
        raise HTTPException(status_code=404, detail="Food intake record not found")
    fi.food_description = record.food_description
    fi.quantity = record.quantity
    fi.calories = record.calories
    fi.meal_type = record.meal_type
    fi.intake_date = record.intake_date
    fi.intake_time = record.intake_time
    fi.note = record.note
    await db.commit()
    await db.refresh(fi)
    return fi


@router.delete("/food-intake/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_food_intake(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(FoodIntake).where(FoodIntake.id == record_id))
    fi = result.scalars().first()
    if not fi:
        raise HTTPException(status_code=404, detail="Food intake record not found")
    await db.delete(fi)
    await db.commit()


# --- PHYSICAL ACTIVITY ---
@router.post("/physical-activity", response_model=PhysicalActivityResponse, status_code=status.HTTP_201_CREATED)
async def create_physical_activity(
    record: PhysicalActivityCreate,
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    pa = PhysicalActivity(
        local_id=record.local_id,
        user_id=user_id,
        exercise_type=record.exercise_type,
        intensity_level=record.intensity_level,
        duration_minutes=record.duration_minutes,
        exercise_time=record.exercise_time,
        calories_burned=record.calories_burned,
        exercise_date=record.exercise_date,
        note=record.note,
    )
    db.add(pa)
    await db.commit()
    await db.refresh(pa)
    return pa


@router.get("/physical-activity/{user_id}", response_model=List[PhysicalActivityResponse])
async def get_physical_activity_for_user(
    user_id: int,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(PhysicalActivity).where(PhysicalActivity.user_id == user_id).order_by(PhysicalActivity.created_at.desc()).limit(limit)
    )
    return result.scalars().all()


@router.get("/physical-activity/record/{record_id}", response_model=PhysicalActivityResponse)
async def get_physical_activity_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(PhysicalActivity).where(PhysicalActivity.id == record_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Physical activity record not found")
    return item


@router.put("/physical-activity/{record_id}", response_model=PhysicalActivityResponse)
async def update_physical_activity(
    record_id: int,
    record: PhysicalActivityCreate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(PhysicalActivity).where(PhysicalActivity.id == record_id))
    pa = result.scalars().first()
    if not pa:
        raise HTTPException(status_code=404, detail="Physical activity record not found")
    pa.exercise_type = record.exercise_type
    pa.intensity_level = record.intensity_level
    pa.duration_minutes = record.duration_minutes
    pa.exercise_time = record.exercise_time
    pa.calories_burned = record.calories_burned
    pa.exercise_date = record.exercise_date
    pa.note = record.note
    await db.commit()
    await db.refresh(pa)
    return pa


@router.delete("/physical-activity/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_physical_activity(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(PhysicalActivity).where(PhysicalActivity.id == record_id))
    pa = result.scalars().first()
    if not pa:
        raise HTTPException(status_code=404, detail="Physical activity record not found")
    await db.delete(pa)
    await db.commit()


# --- MEDICATION PRESCRIPTIONS ---
@router.post("/medication-prescription", response_model=MedicationPrescriptionResponse, status_code=status.HTTP_201_CREATED)
async def create_medication_prescription(
    record: MedicationPrescriptionCreate,
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    mp = MedicationPrescription(
        local_id=record.local_id,
        user_id=user_id,
        medication_name=record.medication_name,
        medication_type=record.medication_type,
        dosage=record.dosage,
        frequency=record.frequency,
        note=record.note,
        active=record.active,
    )
    db.add(mp)
    await db.commit()
    await db.refresh(mp)
    return mp


@router.get("/medication-prescription/{user_id}", response_model=List[MedicationPrescriptionResponse])
async def get_medication_prescriptions_for_user(
    user_id: int,
    active_only: bool = False,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    query = select(MedicationPrescription).where(MedicationPrescription.user_id == user_id)
    if active_only:
        query = query.where(MedicationPrescription.active == True)
    query = query.order_by(MedicationPrescription.created_at.desc()).limit(limit)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/medication-prescription/record/{record_id}", response_model=MedicationPrescriptionResponse)
async def get_medication_prescription_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(MedicationPrescription).where(MedicationPrescription.id == record_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Medication prescription not found")
    return item


@router.put("/medication-prescription/{record_id}", response_model=MedicationPrescriptionResponse)
async def update_medication_prescription(
    record_id: int,
    record: MedicationPrescriptionCreate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(MedicationPrescription).where(MedicationPrescription.id == record_id))
    mp = result.scalars().first()
    if not mp:
        raise HTTPException(status_code=404, detail="Medication prescription not found")
    mp.medication_name = record.medication_name
    mp.medication_type = record.medication_type
    mp.dosage = record.dosage
    mp.frequency = record.frequency
    mp.note = record.note
    mp.active = record.active
    await db.commit()
    await db.refresh(mp)
    return mp


@router.delete("/medication-prescription/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_medication_prescription(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(MedicationPrescription).where(MedicationPrescription.id == record_id))
    mp = result.scalars().first()
    if not mp:
        raise HTTPException(status_code=404, detail="Medication prescription not found")
    await db.delete(mp)
    await db.commit()


# --- MEDICATION INTAKE ---
@router.post("/medication-intake", response_model=MedicationIntakeResponse, status_code=status.HTTP_201_CREATED)
async def create_medication_intake(
    record: MedicationIntakeCreate,
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    mi = MedicationIntake(
        local_id=record.local_id,
        user_id=user_id,
        medication_id=record.medication_id,
        local_medication_id=record.local_medication_id,
        dosage_taken=record.dosage_taken,
        session=record.session,
        intake_date=record.intake_date,
        intake_time=record.intake_time,
        note=record.note,
    )
    db.add(mi)
    await db.commit()
    await db.refresh(mi)
    return mi


@router.get("/medication-intake/{user_id}", response_model=List[MedicationIntakeResponse])
async def get_medication_intake_for_user(
    user_id: int,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(MedicationIntake).where(MedicationIntake.user_id == user_id).order_by(MedicationIntake.created_at.desc()).limit(limit)
    )
    return result.scalars().all()


@router.get("/medication-intake/record/{record_id}", response_model=MedicationIntakeResponse)
async def get_medication_intake_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(MedicationIntake).where(MedicationIntake.id == record_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Medication intake record not found")
    return item


@router.put("/medication-intake/{record_id}", response_model=MedicationIntakeResponse)
async def update_medication_intake(
    record_id: int,
    record: MedicationIntakeCreate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(MedicationIntake).where(MedicationIntake.id == record_id))
    mi = result.scalars().first()
    if not mi:
        raise HTTPException(status_code=404, detail="Medication intake record not found")
    mi.medication_id = record.medication_id
    mi.local_medication_id = record.local_medication_id
    mi.dosage_taken = record.dosage_taken
    mi.session = record.session
    mi.intake_date = record.intake_date
    mi.intake_time = record.intake_time
    mi.note = record.note
    await db.commit()
    await db.refresh(mi)
    return mi


@router.delete("/medication-intake/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_medication_intake(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(MedicationIntake).where(MedicationIntake.id == record_id))
    mi = result.scalars().first()
    if not mi:
        raise HTTPException(status_code=404, detail="Medication intake record not found")
    await db.delete(mi)
    await db.commit()


# --- APPOINTMENTS ---
@router.post("/appointment", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
async def create_appointment(
    record: AppointmentCreate,
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    ap = Appointment(
        local_id=record.local_id,
        user_id=user_id,
        appointment_with=record.appointment_with,
        appointment_type=record.appointment_type,
        appointment_date=record.appointment_date,
        appointment_status=record.appointment_status,
        appointment_outcome=record.appointment_outcome,
    )
    db.add(ap)
    await db.commit()
    await db.refresh(ap)
    return ap


@router.get("/appointment/{user_id}", response_model=List[AppointmentResponse])
async def get_appointments_for_user(
    user_id: int,
    status: Optional[str] = None,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    query = select(Appointment).where(Appointment.user_id == user_id)
    if status:
        query = query.where(Appointment.appointment_status == status)
    query = query.order_by(Appointment.appointment_date.desc()).limit(limit)
    result = await db.execute(query)
    return result.scalars().all()


@router.get("/appointment/record/{record_id}", response_model=AppointmentResponse)
async def get_appointment_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Appointment).where(Appointment.id == record_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Appointment record not found")
    return item


@router.put("/appointment/{record_id}", response_model=AppointmentResponse)
async def update_appointment(
    record_id: int,
    record: AppointmentCreate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Appointment).where(Appointment.id == record_id))
    ap = result.scalars().first()
    if not ap:
        raise HTTPException(status_code=404, detail="Appointment record not found")
    ap.appointment_with = record.appointment_with
    ap.appointment_type = record.appointment_type
    ap.appointment_date = record.appointment_date
    ap.appointment_status = record.appointment_status
    ap.appointment_outcome = record.appointment_outcome
    await db.commit()
    await db.refresh(ap)
    return ap


@router.delete("/appointment/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_appointment(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Appointment).where(Appointment.id == record_id))
    ap = result.scalars().first()
    if not ap:
        raise HTTPException(status_code=404, detail="Appointment record not found")
    await db.delete(ap)
    await db.commit()


# --- BODY MEASUREMENTS ---
@router.post("/body-measurement", response_model=BodyMeasurementResponse, status_code=status.HTTP_201_CREATED)
async def create_body_measurement(
    record: BodyMeasurementCreate,
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    bmi = record.bmi
    if bmi is None:
        try:
            h = float(record.height_cm) / 100.0
            if h > 0:
                bmi = round(float(record.weight_kg) / (h * h), 2)
        except Exception:
            bmi = 0.0

    bm = BodyMeasurement(
        local_id=record.local_id,
        user_id=user_id,
        height_cm=record.height_cm,
        weight_kg=record.weight_kg,
        bmi=bmi,
        measurement_date=record.measurement_date,
        measurement_time=record.measurement_time,
        note=record.note,
    )
    db.add(bm)
    await db.commit()
    await db.refresh(bm)
    return bm


@router.get("/body-measurement/{user_id}", response_model=List[BodyMeasurementResponse])
async def get_body_measurements_for_user(
    user_id: int,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(BodyMeasurement).where(BodyMeasurement.user_id == user_id).order_by(BodyMeasurement.created_at.desc()).limit(limit)
    )
    return result.scalars().all()


@router.get("/body-measurement/record/{record_id}", response_model=BodyMeasurementResponse)
async def get_body_measurement_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(BodyMeasurement).where(BodyMeasurement.id == record_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Body measurement record not found")
    return item


@router.put("/body-measurement/{record_id}", response_model=BodyMeasurementResponse)
async def update_body_measurement(
    record_id: int,
    record: BodyMeasurementCreate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(BodyMeasurement).where(BodyMeasurement.id == record_id))
    bm = result.scalars().first()
    if not bm:
        raise HTTPException(status_code=404, detail="Body measurement record not found")

    bmi = record.bmi
    if bmi is None:
        try:
            h = float(record.height_cm) / 100.0
            if h > 0:
                bmi = round(float(record.weight_kg) / (h * h), 2)
        except Exception:
            bmi = 0.0

    bm.height_cm = record.height_cm
    bm.weight_kg = record.weight_kg
    bm.bmi = bmi
    bm.measurement_date = record.measurement_date
    bm.measurement_time = record.measurement_time
    bm.note = record.note
    await db.commit()
    await db.refresh(bm)
    return bm


@router.delete("/body-measurement/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_body_measurement(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(BodyMeasurement).where(BodyMeasurement.id == record_id))
    bm = result.scalars().first()
    if not bm:
        raise HTTPException(status_code=404, detail="Body measurement record not found")
    await db.delete(bm)
    await db.commit()


# --- SYMPTOMS ---
@router.post("/symptom", response_model=SymptomResponse, status_code=status.HTTP_201_CREATED)
async def create_symptom(
    record: SymptomCreate,
    user_id: int,
    db: AsyncSession = Depends(get_db),
):
    sm = Symptom(
        local_id=record.local_id,
        user_id=user_id,
        symptom_name=record.symptom_name,
        severity=record.severity,
        note=record.note,
        recorded_date=record.recorded_date,
        recorded_time=record.recorded_time,
    )
    db.add(sm)
    await db.commit()
    await db.refresh(sm)
    return sm


@router.get("/symptom/{user_id}", response_model=List[SymptomResponse])
async def get_symptoms_for_user(
    user_id: int,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Symptom).where(Symptom.user_id == user_id).order_by(Symptom.created_at.desc()).limit(limit)
    )
    return result.scalars().all()


@router.get("/symptom/record/{record_id}", response_model=SymptomResponse)
async def get_symptom_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Symptom).where(Symptom.id == record_id))
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Symptom record not found")
    return item


@router.put("/symptom/{record_id}", response_model=SymptomResponse)
async def update_symptom(
    record_id: int,
    record: SymptomCreate,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Symptom).where(Symptom.id == record_id))
    sm = result.scalars().first()
    if not sm:
        raise HTTPException(status_code=404, detail="Symptom record not found")
    sm.symptom_name = record.symptom_name
    sm.severity = record.severity
    sm.note = record.note
    sm.recorded_date = record.recorded_date
    sm.recorded_time = record.recorded_time
    await db.commit()
    await db.refresh(sm)
    return sm


@router.delete("/symptom/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_symptom(
    record_id: int,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Symptom).where(Symptom.id == record_id))
    sm = result.scalars().first()
    if not sm:
        raise HTTPException(status_code=404, detail="Symptom record not found")
    await db.delete(sm)
    await db.commit()
