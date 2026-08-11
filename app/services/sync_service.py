import logging
from typing import Any, Dict, List
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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
from app.schemas.health import SyncPayload, SyncResponse

logger = logging.getLogger(__name__)


def _parse_date(value):
    if value is None or value == "":
        return None
    return value


def _parse_time(value):
    if value is None or value == "":
        return None
    return value


def _parse_datetime(value):
    if value is None or value == "":
        return None
    return value


def _split_datetime(dt_str, date_key="date", time_key="time"):
    """Utility: if dt_str contains 'T', split into date and time parts."""
    date_val = None
    time_val = None
    if dt_str and "T" in str(dt_str):
        parts = str(dt_str).split("T")
        date_val = parts[0]
        if len(parts) > 1:
            time_val = parts[1].split("+")[0].split("Z")[0]
    return date_val, time_val


class SyncDataService:
    @staticmethod
    async def process_sync(db: AsyncSession, payload: SyncPayload) -> SyncResponse:
        user_id = payload.user_id
        synced_ids: Dict[str, List[int]] = {
            "blood_sugar": [],
            "blood_pressure": [],
            "food_intake": [],
            "physical_activity": [],
            "exercises": [],
            "medication_prescriptions": [],
            "medication_intake": [],
            "medication_dosages": [],
            "appointments": [],
            "body_measurements": [],
            "symptoms": [],
        }

        # 1. Sync Blood Sugar
        for item in payload.blood_sugar:
            try:
                local_id = item.get("local_id")
                level = item.get("blood_sugar_level") or item.get("level")
                if level is None:
                    continue

                unit = item.get("blood_measurement_unit") or item.get("unit", "mg/dL")
                meal_relation = item.get("blood_measurement_context") or item.get("meal_relation")
                type_measurement = item.get("type_measurement")
                note = item.get("notes") or item.get("note")

                dt_str = item.get("blood_measurement_time")
                date_taken = _parse_date(item.get("date_taken_on"))
                time_taken = _parse_time(item.get("time_taken_on"))
                if dt_str and "T" in str(dt_str):
                    d, t = _split_datetime(dt_str)
                    date_taken = d or date_taken
                    time_taken = t or time_taken

                bs = BloodSugar(
                    local_id=local_id,
                    user_id=user_id,
                    level=float(level),
                    unit=unit,
                    meal_relation=meal_relation,
                    type_measurement=type_measurement,
                    date_taken_on=date_taken,
                    time_taken_on=time_taken,
                    note=note,
                )
                db.add(bs)
                if local_id is not None:
                    synced_ids["blood_sugar"].append(local_id)
            except Exception as e:
                logger.error(f"Error syncing blood sugar item {item}: {e}")

        # 2. Sync Blood Pressure
        for item in payload.blood_pressure:
            try:
                local_id = item.get("local_id")
                systolic = item.get("systolic")
                diastolic = item.get("diastolic")
                if systolic is None or diastolic is None:
                    continue

                pulse = item.get("pulse")
                note = item.get("note") or item.get("notes")
                date_taken = _parse_date(item.get("date_taken_on"))
                time_taken = _parse_time(item.get("time_taken_on"))

                bp_dt = item.get("blood_pressure_time")
                if bp_dt and "T" in str(bp_dt):
                    d, t = _split_datetime(bp_dt)
                    date_taken = d or date_taken
                    time_taken = t or time_taken

                bp = BloodPressure(
                    local_id=local_id,
                    user_id=user_id,
                    systolic=int(systolic),
                    diastolic=int(diastolic),
                    pulse=int(pulse) if pulse else None,
                    date_taken_on=date_taken,
                    time_taken_on=time_taken,
                    note=note,
                )
                db.add(bp)
                if local_id is not None:
                    synced_ids["blood_pressure"].append(local_id)
            except Exception as e:
                logger.error(f"Error syncing blood pressure item {item}: {e}")

        # 3. Sync Food Intake
        for item in payload.food_intake:
            try:
                local_id = item.get("local_id")
                food_desc = item.get("food_description")
                if not food_desc:
                    continue

                food = FoodIntake(
                    local_id=local_id,
                    user_id=user_id,
                    food_description=food_desc,
                    quantity=item.get("quantity"),
                    calories=item.get("calories"),
                    meal_type=item.get("meal_type"),
                    intake_date=_parse_date(item.get("intake_date")),
                    intake_time=_parse_time(item.get("intake_time")),
                    note=item.get("note"),
                )
                db.add(food)
                if local_id is not None:
                    synced_ids["food_intake"].append(local_id)
            except Exception as e:
                logger.error(f"Error syncing food intake item {item}: {e}")

        # 4. Sync Physical Activity (exercises)
        for item in payload.exercises:
            try:
                local_id = item.get("local_id")
                exercise_type = item.get("exercise_type") or item.get("type")
                duration = item.get("duration_minutes") or item.get("duration")
                if not exercise_type or duration is None:
                    continue

                exercise_date = _parse_date(item.get("exercise_date"))
                exercise_time = _parse_time(item.get("exercise_time"))

                ex_dt = item.get("activity_time") or item.get("exercise_datetime")
                if ex_dt and "T" in str(ex_dt):
                    d, t = _split_datetime(ex_dt)
                    exercise_date = d or exercise_date
                    exercise_time = t or exercise_time

                pa = PhysicalActivity(
                    local_id=local_id,
                    user_id=user_id,
                    exercise_type=exercise_type,
                    intensity_level=item.get("intensity_level") or item.get("intensity"),
                    duration_minutes=int(duration),
                    exercise_time=exercise_time,
                    calories_burned=item.get("calories_burned"),
                    exercise_date=exercise_date,
                    note=item.get("note"),
                )
                db.add(pa)
                if local_id is not None:
                    synced_ids["exercises"].append(local_id)
                    synced_ids["physical_activity"].append(local_id)
            except Exception as e:
                logger.error(f"Error syncing physical activity item {item}: {e}")

        # 5. Sync Medication Prescriptions
        for item in payload.medication_prescriptions:
            try:
                local_id = item.get("local_id")
                med_name = item.get("medication_name") or item.get("name")
                dosage = item.get("dosage")
                frequency = item.get("frequency")
                if not med_name or dosage is None or frequency is None:
                    continue

                mp = MedicationPrescription(
                    local_id=local_id,
                    user_id=user_id,
                    medication_name=med_name,
                    medication_type=item.get("medication_type") or item.get("type", "Other"),
                    dosage=dosage,
                    frequency=int(frequency),
                    note=item.get("note"),
                    active=bool(item.get("active", True)),
                )
                db.add(mp)
                if local_id is not None:
                    synced_ids["medication_prescriptions"].append(local_id)
            except Exception as e:
                logger.error(f"Error syncing medication prescription item {item}: {e}")

        # 6. Sync Medication Intake (medication_dosages)
        for item in payload.medication_dosages:
            try:
                local_id = item.get("local_id")
                dosage_taken = item.get("dosage_taken") or item.get("dosage")
                session_val = item.get("session") or item.get("time_of_day")
                intake_date = _parse_date(item.get("intake_date"))
                intake_time = _parse_time(item.get("intake_time"))
                if not dosage_taken or not session_val:
                    continue

                mi_dt = item.get("dosage_datetime")
                if mi_dt and "T" in str(mi_dt):
                    d, t = _split_datetime(mi_dt)
                    intake_date = d or intake_date
                    intake_time = t or intake_time

                mi = MedicationIntake(
                    local_id=local_id,
                    user_id=user_id,
                    medication_id=item.get("medication_id"),
                    local_medication_id=item.get("local_medication_id"),
                    dosage_taken=dosage_taken,
                    session=session_val,
                    intake_date=intake_date,
                    intake_time=intake_time,
                    note=item.get("note"),
                )
                db.add(mi)
                if local_id is not None:
                    synced_ids["medication_dosages"].append(local_id)
                    synced_ids["medication_intake"].append(local_id)
            except Exception as e:
                logger.error(f"Error syncing medication intake item {item}: {e}")

        # 7. Sync Appointments
        for item in payload.appointments:
            try:
                local_id = item.get("local_id")
                appt_with = item.get("appointment_with") or item.get("with") or item.get("doctor")
                appt_type = item.get("appointment_type") or item.get("type", "Checkup")
                appt_date = _parse_datetime(item.get("appointment_date") or item.get("datetime") or item.get("date"))
                appt_status = item.get("appointment_status") or item.get("status", "Scheduled")
                if not appt_with or not appt_date:
                    continue

                ap = Appointment(
                    local_id=local_id,
                    user_id=user_id,
                    appointment_with=appt_with,
                    appointment_type=appt_type,
                    appointment_date=appt_date,
                    appointment_status=appt_status,
                    appointment_outcome=item.get("appointment_outcome") or item.get("outcome"),
                )
                db.add(ap)
                if local_id is not None:
                    synced_ids["appointments"].append(local_id)
            except Exception as e:
                logger.error(f"Error syncing appointment item {item}: {e}")

        # 8. Sync Body Measurements
        for item in payload.body_measurements:
            try:
                local_id = item.get("local_id")
                height = item.get("height_cm") or item.get("height")
                weight = item.get("weight_kg") or item.get("weight")
                measurement_date = _parse_date(item.get("measurement_date") or item.get("date"))
                measurement_time = _parse_time(item.get("measurement_time") or item.get("time"))
                if height is None or weight is None:
                    continue

                bmi = item.get("bmi")
                if bmi is None:
                    try:
                        h = float(height) / 100.0
                        if h > 0:
                            bmi = round(float(weight) / (h * h), 2)
                    except Exception:
                        bmi = 0.0

                bm = BodyMeasurement(
                    local_id=local_id,
                    user_id=user_id,
                    height_cm=float(height),
                    weight_kg=float(weight),
                    bmi=float(bmi),
                    measurement_date=measurement_date,
                    measurement_time=measurement_time,
                    note=item.get("note"),
                )
                db.add(bm)
                if local_id is not None:
                    synced_ids["body_measurements"].append(local_id)
            except Exception as e:
                logger.error(f"Error syncing body measurement item {item}: {e}")

        # 9. Sync Symptoms
        for item in payload.symptoms:
            try:
                local_id = item.get("local_id")
                symptom_name = item.get("symptom_name") or item.get("name")
                if not symptom_name:
                    continue

                recorded_date = _parse_date(item.get("recorded_date") or item.get("date"))
                recorded_time = _parse_time(item.get("recorded_time") or item.get("time"))

                sym_dt = item.get("symptom_datetime")
                if sym_dt and "T" in str(sym_dt):
                    d, t = _split_datetime(sym_dt)
                    recorded_date = d or recorded_date
                    recorded_time = t or recorded_time

                severity = item.get("severity")
                sm = Symptom(
                    local_id=local_id,
                    user_id=user_id,
                    symptom_name=symptom_name,
                    severity=int(severity) if severity is not None else None,
                    note=item.get("note"),
                    recorded_date=recorded_date,
                    recorded_time=recorded_time,
                )
                db.add(sm)
                if local_id is not None:
                    synced_ids["symptoms"].append(local_id)
            except Exception as e:
                logger.error(f"Error syncing symptom item {item}: {e}")

        await db.commit()

        # Build server data for response
        server_data: Dict[str, List[Dict[str, Any]]] = {}

        bs_query = await db.execute(select(BloodSugar).where(BloodSugar.user_id == user_id).limit(50))
        server_bs = bs_query.scalars().all()
        server_data["blood_sugar"] = [
            {
                "id": b.id,
                "local_id": b.local_id,
                "blood_sugar_level": float(b.level),
                "blood_measurement_unit": b.unit,
                "blood_measurement_context": b.meal_relation,
                "type_measurement": b.type_measurement,
                "date_taken_on": str(b.date_taken_on) if b.date_taken_on else None,
                "time_taken_on": str(b.time_taken_on) if b.time_taken_on else None,
                "notes": b.note,
            }
            for b in server_bs
        ]

        bp_query = await db.execute(select(BloodPressure).where(BloodPressure.user_id == user_id).limit(50))
        server_bp = bp_query.scalars().all()
        server_data["blood_pressure"] = [
            {
                "id": b.id,
                "local_id": b.local_id,
                "systolic": b.systolic,
                "diastolic": b.diastolic,
                "pulse": b.pulse,
                "date_taken_on": str(b.date_taken_on) if b.date_taken_on else None,
                "time_taken_on": str(b.time_taken_on) if b.time_taken_on else None,
                "note": b.note,
            }
            for b in server_bp
        ]

        fi_query = await db.execute(select(FoodIntake).where(FoodIntake.user_id == user_id).limit(50))
        server_fi = fi_query.scalars().all()
        server_data["food_intake"] = [
            {
                "id": f.id,
                "local_id": f.local_id,
                "food_description": f.food_description,
                "quantity": f.quantity,
                "calories": f.calories,
                "meal_type": f.meal_type,
                "intake_date": str(f.intake_date) if f.intake_date else None,
                "intake_time": str(f.intake_time) if f.intake_time else None,
                "note": f.note,
            }
            for f in server_fi
        ]

        pa_query = await db.execute(select(PhysicalActivity).where(PhysicalActivity.user_id == user_id).limit(50))
        server_pa = pa_query.scalars().all()
        server_data["exercises"] = [
            {
                "id": p.id,
                "local_id": p.local_id,
                "exercise_type": p.exercise_type,
                "intensity_level": p.intensity_level,
                "duration_minutes": p.duration_minutes,
                "exercise_time": str(p.exercise_time) if p.exercise_time else None,
                "calories_burned": p.calories_burned,
                "exercise_date": str(p.exercise_date) if p.exercise_date else None,
                "note": p.note,
            }
            for p in server_pa
        ]

        mp_query = await db.execute(select(MedicationPrescription).where(MedicationPrescription.user_id == user_id).limit(50))
        server_mp = mp_query.scalars().all()
        server_data["medication_prescriptions"] = [
            {
                "id": m.id,
                "local_id": m.local_id,
                "medication_name": m.medication_name,
                "medication_type": m.medication_type,
                "dosage": m.dosage,
                "frequency": m.frequency,
                "active": m.active,
                "note": m.note,
            }
            for m in server_mp
        ]

        mi_query = await db.execute(select(MedicationIntake).where(MedicationIntake.user_id == user_id).limit(50))
        server_mi = mi_query.scalars().all()
        server_data["medication_dosages"] = [
            {
                "id": m.id,
                "local_id": m.local_id,
                "medication_id": m.medication_id,
                "local_medication_id": m.local_medication_id,
                "dosage_taken": m.dosage_taken,
                "session": m.session,
                "intake_date": str(m.intake_date) if m.intake_date else None,
                "intake_time": str(m.intake_time) if m.intake_time else None,
                "note": m.note,
            }
            for m in server_mi
        ]

        ap_query = await db.execute(select(Appointment).where(Appointment.user_id == user_id).limit(50))
        server_ap = ap_query.scalars().all()
        server_data["appointments"] = [
            {
                "id": a.id,
                "local_id": a.local_id,
                "appointment_with": a.appointment_with,
                "appointment_type": a.appointment_type,
                "appointment_date": str(a.appointment_date) if a.appointment_date else None,
                "appointment_status": a.appointment_status,
                "appointment_outcome": a.appointment_outcome,
            }
            for a in server_ap
        ]

        bm_query = await db.execute(select(BodyMeasurement).where(BodyMeasurement.user_id == user_id).limit(50))
        server_bm = bm_query.scalars().all()
        server_data["body_measurements"] = [
            {
                "id": m.id,
                "local_id": m.local_id,
                "height_cm": float(m.height_cm),
                "weight_kg": float(m.weight_kg),
                "bmi": float(m.bmi),
                "measurement_date": str(m.measurement_date) if m.measurement_date else None,
                "measurement_time": str(m.measurement_time) if m.measurement_time else None,
                "note": m.note,
            }
            for m in server_bm
        ]

        sym_query = await db.execute(select(Symptom).where(Symptom.user_id == user_id).limit(50))
        server_sym = sym_query.scalars().all()
        server_data["symptoms"] = [
            {
                "id": s.id,
                "local_id": s.local_id,
                "symptom_name": s.symptom_name,
                "severity": s.severity,
                "recorded_date": str(s.recorded_date) if s.recorded_date else None,
                "recorded_time": str(s.recorded_time) if s.recorded_time else None,
                "note": s.note,
            }
            for s in server_sym
        ]

        return SyncResponse(
            success=True,
            synced_ids=synced_ids,
            server_data=server_data,
        )
