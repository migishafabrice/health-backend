from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.models import (
    BloodPressure,
    BloodSugar,
    BodyMeasurement,
    FoodIntake,
    MedicationIntake,
    MedicationPrescription,
    PhysicalActivity,
    Profile,
    Symptom,
)
from app.schemas.health import (
    BloodPressureCreate,
    BloodPressureResponse,
    BloodSugarCreate,
    BloodSugarResponse,
    BodyMeasurementCreate,
    BodyMeasurementResponse,
    FoodIntakeCreate,
    FoodIntakeResponse,
    MedicationIntakeCreate,
    MedicationIntakeResponse,
    MedicationPrescriptionCreate,
    MedicationPrescriptionResponse,
    PhysicalActivityCreate,
    PhysicalActivityResponse,
    SymptomCreate,
    SymptomResponse,
)

router = APIRouter()


def _assert_same_user(requested_user_id: Optional[int], current_user: Profile) -> int:
    if requested_user_id is not None and requested_user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Not authorized to access another user's health records",
        )
    return current_user.id


def _compute_bmi(height_cm: float, weight_kg: float) -> float:
    height_m = float(height_cm) / 100.0
    if height_m <= 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="height_cm must be greater than zero",
        )
    bmi = round(float(weight_kg) / (height_m * height_m), 2)
    if bmi >= 100.0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="height_cm and weight_kg give an impossible BMI; please check both values",
        )
    return bmi


# --- BLOOD SUGAR ---
@router.post(
    "/blood-sugar",
    response_model=BloodSugarResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_blood_sugar(
    record: BloodSugarCreate,
    user_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id or record.user_id, current_user)
    bs = BloodSugar(
        local_id=record.local_id,
        user_id=owner_id,
        level=record.blood_sugar_level,
        unit=record.blood_measurement_unit,
        meal_relation=record.blood_measurement_context,
        type_measurement=record.type_measurement,
        date_taken_on=record.date_taken_on,
        time_taken_on=record.time_taken_on,
        note=record.note,
    )
    if record.record_uuid:
        bs.record_uuid = record.record_uuid
    db.add(bs)
    await db.commit()
    await db.refresh(bs)
    return bs


@router.get("/blood-sugar/{user_id}", response_model=List[BloodSugarResponse])
async def get_blood_sugar_for_user(
    user_id: int,
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id, current_user)
    result = await db.execute(
        select(BloodSugar)
        .where(BloodSugar.user_id == owner_id, BloodSugar.deleted_at.is_(None))
        .order_by(BloodSugar.date_taken_on.desc(), BloodSugar.created_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


@router.get("/blood-sugar/record/{record_id}", response_model=BloodSugarResponse)
async def get_blood_sugar_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(BloodSugar).where(
            BloodSugar.id == record_id,
            BloodSugar.user_id == current_user.id,
            BloodSugar.deleted_at.is_(None),
        )
    )
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Blood sugar record not found")
    return item


@router.put("/blood-sugar/{record_id}", response_model=BloodSugarResponse)
async def update_blood_sugar(
    record_id: int,
    record: BloodSugarCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(BloodSugar).where(
            BloodSugar.id == record_id,
            BloodSugar.user_id == current_user.id,
            BloodSugar.deleted_at.is_(None),
        )
    )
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
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(BloodSugar).where(
            BloodSugar.id == record_id,
            BloodSugar.user_id == current_user.id,
            BloodSugar.deleted_at.is_(None),
        )
    )
    bs = result.scalars().first()
    if not bs:
        raise HTTPException(status_code=404, detail="Blood sugar record not found")
    bs.deleted_at = datetime.now(timezone.utc)
    await db.commit()


# --- BLOOD PRESSURE ---
@router.post(
    "/blood-pressure",
    response_model=BloodPressureResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_blood_pressure(
    record: BloodPressureCreate,
    user_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id or record.user_id, current_user)
    bp = BloodPressure(
        local_id=record.local_id,
        user_id=owner_id,
        systolic=record.systolic,
        diastolic=record.diastolic,
        pulse=record.pulse,
        date_taken_on=record.date_taken_on,
        time_taken_on=record.time_taken_on,
        note=record.note,
    )
    if record.record_uuid:
        bp.record_uuid = record.record_uuid
    db.add(bp)
    await db.commit()
    await db.refresh(bp)
    return bp


@router.get("/blood-pressure/{user_id}", response_model=List[BloodPressureResponse])
async def get_blood_pressure_for_user(
    user_id: int,
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id, current_user)
    result = await db.execute(
        select(BloodPressure)
        .where(BloodPressure.user_id == owner_id, BloodPressure.deleted_at.is_(None))
        .order_by(BloodPressure.date_taken_on.desc(), BloodPressure.created_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


@router.get("/blood-pressure/record/{record_id}", response_model=BloodPressureResponse)
async def get_blood_pressure_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(BloodPressure).where(
            BloodPressure.id == record_id,
            BloodPressure.user_id == current_user.id,
            BloodPressure.deleted_at.is_(None),
        )
    )
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Blood pressure record not found")
    return item


@router.put("/blood-pressure/{record_id}", response_model=BloodPressureResponse)
async def update_blood_pressure(
    record_id: int,
    record: BloodPressureCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(BloodPressure).where(
            BloodPressure.id == record_id,
            BloodPressure.user_id == current_user.id,
            BloodPressure.deleted_at.is_(None),
        )
    )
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
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(BloodPressure).where(
            BloodPressure.id == record_id,
            BloodPressure.user_id == current_user.id,
            BloodPressure.deleted_at.is_(None),
        )
    )
    bp = result.scalars().first()
    if not bp:
        raise HTTPException(status_code=404, detail="Blood pressure record not found")
    bp.deleted_at = datetime.now(timezone.utc)
    await db.commit()


# --- FOOD INTAKE ---
@router.post(
    "/food-intake",
    response_model=FoodIntakeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_food_intake(
    record: FoodIntakeCreate,
    user_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id or record.user_id, current_user)
    fi = FoodIntake(
        local_id=record.local_id,
        user_id=owner_id,
        food_description=record.food_description,
        quantity=record.quantity,
        calories=record.calories,
        meal_type=record.meal_type,
        portion_size=record.portion_size,
        intake_date=record.intake_date,
        intake_time=record.intake_time,
        note=record.note,
    )
    if record.record_uuid:
        fi.record_uuid = record.record_uuid
    db.add(fi)
    await db.commit()
    await db.refresh(fi)
    return fi


@router.get("/food-intake/{user_id}", response_model=List[FoodIntakeResponse])
async def get_food_intake_for_user(
    user_id: int,
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id, current_user)
    result = await db.execute(
        select(FoodIntake)
        .where(FoodIntake.user_id == owner_id, FoodIntake.deleted_at.is_(None))
        .order_by(FoodIntake.intake_date.desc(), FoodIntake.created_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


@router.get("/food-intake/record/{record_id}", response_model=FoodIntakeResponse)
async def get_food_intake_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(FoodIntake).where(
            FoodIntake.id == record_id,
            FoodIntake.user_id == current_user.id,
            FoodIntake.deleted_at.is_(None),
        )
    )
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Food intake record not found")
    return item


@router.put("/food-intake/{record_id}", response_model=FoodIntakeResponse)
async def update_food_intake(
    record_id: int,
    record: FoodIntakeCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(FoodIntake).where(
            FoodIntake.id == record_id,
            FoodIntake.user_id == current_user.id,
            FoodIntake.deleted_at.is_(None),
        )
    )
    fi = result.scalars().first()
    if not fi:
        raise HTTPException(status_code=404, detail="Food intake record not found")
    fi.food_description = record.food_description
    fi.quantity = record.quantity
    fi.calories = record.calories
    fi.meal_type = record.meal_type
    fi.portion_size = record.portion_size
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
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(FoodIntake).where(
            FoodIntake.id == record_id,
            FoodIntake.user_id == current_user.id,
            FoodIntake.deleted_at.is_(None),
        )
    )
    fi = result.scalars().first()
    if not fi:
        raise HTTPException(status_code=404, detail="Food intake record not found")
    fi.deleted_at = datetime.now(timezone.utc)
    await db.commit()


# --- PHYSICAL ACTIVITY ---
@router.post(
    "/physical-activity",
    response_model=PhysicalActivityResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_physical_activity(
    record: PhysicalActivityCreate,
    user_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id or record.user_id, current_user)
    pa = PhysicalActivity(
        local_id=record.local_id,
        user_id=owner_id,
        exercise_type=record.exercise_type,
        intensity_level=record.intensity_level,
        duration_minutes=record.duration_minutes,
        exercise_time=record.exercise_time,
        calories_burned=record.calories_burned,
        exercise_date=record.exercise_date,
        note=record.note,
    )
    if record.record_uuid:
        pa.record_uuid = record.record_uuid
    db.add(pa)
    await db.commit()
    await db.refresh(pa)
    return pa


@router.get("/physical-activity/{user_id}", response_model=List[PhysicalActivityResponse])
async def get_physical_activity_for_user(
    user_id: int,
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id, current_user)
    result = await db.execute(
        select(PhysicalActivity)
        .where(
            PhysicalActivity.user_id == owner_id,
            PhysicalActivity.deleted_at.is_(None),
        )
        .order_by(PhysicalActivity.exercise_date.desc(), PhysicalActivity.created_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


@router.get(
    "/physical-activity/record/{record_id}", response_model=PhysicalActivityResponse
)
async def get_physical_activity_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(PhysicalActivity).where(
            PhysicalActivity.id == record_id,
            PhysicalActivity.user_id == current_user.id,
            PhysicalActivity.deleted_at.is_(None),
        )
    )
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Physical activity record not found")
    return item


@router.put("/physical-activity/{record_id}", response_model=PhysicalActivityResponse)
async def update_physical_activity(
    record_id: int,
    record: PhysicalActivityCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(PhysicalActivity).where(
            PhysicalActivity.id == record_id,
            PhysicalActivity.user_id == current_user.id,
            PhysicalActivity.deleted_at.is_(None),
        )
    )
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
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(PhysicalActivity).where(
            PhysicalActivity.id == record_id,
            PhysicalActivity.user_id == current_user.id,
            PhysicalActivity.deleted_at.is_(None),
        )
    )
    pa = result.scalars().first()
    if not pa:
        raise HTTPException(status_code=404, detail="Physical activity record not found")
    pa.deleted_at = datetime.now(timezone.utc)
    await db.commit()


# --- MEDICATION PRESCRIPTIONS ---
@router.post(
    "/medication-prescription",
    response_model=MedicationPrescriptionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_medication_prescription(
    record: MedicationPrescriptionCreate,
    user_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id or record.user_id, current_user)
    mp = MedicationPrescription(
        local_id=record.local_id,
        user_id=owner_id,
        medication_name=record.medication_name,
        medication_type=record.medication_type,
        dosage=record.dosage,
        frequency=record.frequency,
        note=record.note,
        active=record.active,
    )
    if record.prescription_uuid:
        mp.prescription_uuid = record.prescription_uuid
    db.add(mp)
    await db.commit()
    await db.refresh(mp)
    return mp


@router.get(
    "/medication-prescription/{user_id}",
    response_model=List[MedicationPrescriptionResponse],
)
async def get_medication_prescriptions_for_user(
    user_id: int,
    active_only: bool = False,
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id, current_user)
    query = select(MedicationPrescription).where(
        MedicationPrescription.user_id == owner_id,
        MedicationPrescription.deleted_at.is_(None),
    )
    if active_only:
        query = query.where(MedicationPrescription.active.is_(True))
    query = query.order_by(MedicationPrescription.created_at.desc()).limit(limit)
    result = await db.execute(query)
    return result.scalars().all()


@router.get(
    "/medication-prescription/record/{record_id}",
    response_model=MedicationPrescriptionResponse,
)
async def get_medication_prescription_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(MedicationPrescription).where(
            MedicationPrescription.id == record_id,
            MedicationPrescription.user_id == current_user.id,
            MedicationPrescription.deleted_at.is_(None),
        )
    )
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Medication prescription not found")
    return item


@router.put(
    "/medication-prescription/{record_id}",
    response_model=MedicationPrescriptionResponse,
)
async def update_medication_prescription(
    record_id: int,
    record: MedicationPrescriptionCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(MedicationPrescription).where(
            MedicationPrescription.id == record_id,
            MedicationPrescription.user_id == current_user.id,
            MedicationPrescription.deleted_at.is_(None),
        )
    )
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


@router.delete(
    "/medication-prescription/{record_id}", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_medication_prescription(
    record_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(MedicationPrescription).where(
            MedicationPrescription.id == record_id,
            MedicationPrescription.user_id == current_user.id,
            MedicationPrescription.deleted_at.is_(None),
        )
    )
    mp = result.scalars().first()
    if not mp:
        raise HTTPException(status_code=404, detail="Medication prescription not found")
    mp.deleted_at = datetime.now(timezone.utc)
    mp.active = False
    await db.commit()


# --- MEDICATION INTAKE ---
@router.post(
    "/medication-intake",
    response_model=MedicationIntakeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_medication_intake(
    record: MedicationIntakeCreate,
    user_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id or record.user_id, current_user)
    resolved_med_id: Optional[int] = None
    if record.medication_id is not None:
        med_res = await db.execute(
            select(MedicationPrescription).where(
                MedicationPrescription.id == record.medication_id,
                MedicationPrescription.user_id == owner_id,
                MedicationPrescription.deleted_at.is_(None),
            )
        )
        med = med_res.scalars().first()
        if not med:
            raise HTTPException(
                status_code=404, detail="Referenced medication prescription not found"
            )
        resolved_med_id = med.id

    mi = MedicationIntake(
        local_id=record.local_id,
        user_id=owner_id,
        medication_id=resolved_med_id,
        local_medication_id=record.local_medication_id,
        dosage_taken=record.dosage_taken,
        session=record.session,
        intake_date=record.intake_date,
        intake_time=record.intake_time,
        note=record.note,
    )
    if record.intake_uuid:
        mi.intake_uuid = record.intake_uuid
    db.add(mi)
    await db.commit()
    await db.refresh(mi)
    return mi


@router.get("/medication-intake/{user_id}", response_model=List[MedicationIntakeResponse])
async def get_medication_intake_for_user(
    user_id: int,
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id, current_user)
    result = await db.execute(
        select(MedicationIntake)
        .where(
            MedicationIntake.user_id == owner_id,
            MedicationIntake.deleted_at.is_(None),
        )
        .order_by(MedicationIntake.intake_date.desc(), MedicationIntake.created_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


@router.get(
    "/medication-intake/record/{record_id}", response_model=MedicationIntakeResponse
)
async def get_medication_intake_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(MedicationIntake).where(
            MedicationIntake.id == record_id,
            MedicationIntake.user_id == current_user.id,
            MedicationIntake.deleted_at.is_(None),
        )
    )
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Medication intake record not found")
    return item


@router.put("/medication-intake/{record_id}", response_model=MedicationIntakeResponse)
async def update_medication_intake(
    record_id: int,
    record: MedicationIntakeCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(MedicationIntake).where(
            MedicationIntake.id == record_id,
            MedicationIntake.user_id == current_user.id,
            MedicationIntake.deleted_at.is_(None),
        )
    )
    mi = result.scalars().first()
    if not mi:
        raise HTTPException(status_code=404, detail="Medication intake record not found")

    if record.medication_id is not None:
        med_res = await db.execute(
            select(MedicationPrescription).where(
                MedicationPrescription.id == record.medication_id,
                MedicationPrescription.user_id == current_user.id,
                MedicationPrescription.deleted_at.is_(None),
            )
        )
        if not med_res.scalars().first():
            raise HTTPException(
                status_code=404, detail="Referenced medication prescription not found"
            )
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
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(MedicationIntake).where(
            MedicationIntake.id == record_id,
            MedicationIntake.user_id == current_user.id,
            MedicationIntake.deleted_at.is_(None),
        )
    )
    mi = result.scalars().first()
    if not mi:
        raise HTTPException(status_code=404, detail="Medication intake record not found")
    mi.deleted_at = datetime.now(timezone.utc)
    await db.commit()


# --- BODY MEASUREMENTS ---
@router.post(
    "/body-measurement",
    response_model=BodyMeasurementResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_body_measurement(
    record: BodyMeasurementCreate,
    user_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id or record.user_id, current_user)
    bmi = _compute_bmi(record.height_cm, record.weight_kg)

    bm = BodyMeasurement(
        local_id=record.local_id,
        user_id=owner_id,
        height_cm=record.height_cm,
        weight_kg=record.weight_kg,
        bmi=bmi,
        measurement_date=record.measurement_date,
        measurement_time=record.measurement_time,
        note=record.note,
    )
    if record.measurement_uuid:
        bm.measurement_uuid = record.measurement_uuid
    db.add(bm)
    await db.commit()
    await db.refresh(bm)
    return bm


@router.get("/body-measurement/{user_id}", response_model=List[BodyMeasurementResponse])
async def get_body_measurements_for_user(
    user_id: int,
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id, current_user)
    result = await db.execute(
        select(BodyMeasurement)
        .where(
            BodyMeasurement.user_id == owner_id,
            BodyMeasurement.deleted_at.is_(None),
        )
        .order_by(BodyMeasurement.measurement_date.desc(), BodyMeasurement.created_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


@router.get(
    "/body-measurement/record/{record_id}", response_model=BodyMeasurementResponse
)
async def get_body_measurement_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(BodyMeasurement).where(
            BodyMeasurement.id == record_id,
            BodyMeasurement.user_id == current_user.id,
            BodyMeasurement.deleted_at.is_(None),
        )
    )
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Body measurement record not found")
    return item


@router.put("/body-measurement/{record_id}", response_model=BodyMeasurementResponse)
async def update_body_measurement(
    record_id: int,
    record: BodyMeasurementCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(BodyMeasurement).where(
            BodyMeasurement.id == record_id,
            BodyMeasurement.user_id == current_user.id,
            BodyMeasurement.deleted_at.is_(None),
        )
    )
    bm = result.scalars().first()
    if not bm:
        raise HTTPException(status_code=404, detail="Body measurement record not found")

    bm.height_cm = record.height_cm
    bm.weight_kg = record.weight_kg
    bm.bmi = _compute_bmi(record.height_cm, record.weight_kg)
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
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(BodyMeasurement).where(
            BodyMeasurement.id == record_id,
            BodyMeasurement.user_id == current_user.id,
            BodyMeasurement.deleted_at.is_(None),
        )
    )
    bm = result.scalars().first()
    if not bm:
        raise HTTPException(status_code=404, detail="Body measurement record not found")
    bm.deleted_at = datetime.now(timezone.utc)
    await db.commit()


# --- SYMPTOMS ---
@router.post(
    "/symptom", response_model=SymptomResponse, status_code=status.HTTP_201_CREATED
)
async def create_symptom(
    record: SymptomCreate,
    user_id: Optional[int] = None,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id or record.user_id, current_user)
    sm = Symptom(
        local_id=record.local_id,
        user_id=owner_id,
        symptom_name=record.symptom_name,
        severity=record.severity,
        note=record.note,
        recorded_date=record.recorded_date,
        recorded_time=record.recorded_time,
    )
    if record.symptom_uuid:
        sm.symptom_uuid = record.symptom_uuid
    db.add(sm)
    await db.commit()
    await db.refresh(sm)
    return sm


@router.get("/symptom/{user_id}", response_model=List[SymptomResponse])
async def get_symptoms_for_user(
    user_id: int,
    limit: int = Query(default=100, ge=1, le=200),
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    owner_id = _assert_same_user(user_id, current_user)
    result = await db.execute(
        select(Symptom)
        .where(Symptom.user_id == owner_id, Symptom.deleted_at.is_(None))
        .order_by(Symptom.recorded_date.desc(), Symptom.created_at.desc())
        .limit(limit)
    )
    return result.scalars().all()


@router.get("/symptom/record/{record_id}", response_model=SymptomResponse)
async def get_symptom_by_id(
    record_id: int,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(Symptom).where(
            Symptom.id == record_id,
            Symptom.user_id == current_user.id,
            Symptom.deleted_at.is_(None),
        )
    )
    item = result.scalars().first()
    if not item:
        raise HTTPException(status_code=404, detail="Symptom record not found")
    return item


@router.put("/symptom/{record_id}", response_model=SymptomResponse)
async def update_symptom(
    record_id: int,
    record: SymptomCreate,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(Symptom).where(
            Symptom.id == record_id,
            Symptom.user_id == current_user.id,
            Symptom.deleted_at.is_(None),
        )
    )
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
    current_user: Profile = Depends(get_current_user),
):
    result = await db.execute(
        select(Symptom).where(
            Symptom.id == record_id,
            Symptom.user_id == current_user.id,
            Symptom.deleted_at.is_(None),
        )
    )
    sm = result.scalars().first()
    if not sm:
        raise HTTPException(status_code=404, detail="Symptom record not found")
    sm.deleted_at = datetime.now(timezone.utc)
    await db.commit()
