"""
Unified Clinical Analytics, Feature Extraction, and Deterministic Scoring Service.

Single source of truth for:
  - Date-windowed health aggregations across all 8 monitoring domains
  - Glucose unit normalization (mmol/L -> mg/dL) and strict HbA1c separation
  - Prescription-based medication adherence (Not Applicable when no active Rx)
  - WHO-scaled physical activity compliance (150 min/week scaled to window)
  - Logging + portion-balance diet compliance (Light / Moderate / Heavy)
  - Severity-weighted symptom burden (1-5 slider -> 0.0-10.0)
  - Deterministic U-shaped CDRI [0.0, 1.0], Control Score [0, 100], Red Flags, and Recommendations
"""

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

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
from app.services.personal_learning import (
    HABIT_MIN_DAYS,
    build_basis,
    early_rating_label,
    habit_days,
    medication_adherence,
    personal_trends,
)
from diacare_ml.cdri.cdri_calculator import (
    evaluate_clinical_cdri,
    is_hba1c_record,
    normalize_glucose_mgdl,
    plain_sum,
    round_half_up,
)
from diacare_ml.decision_support.recommendation_engine import generate_recommendations

_PORTION_SCORES = {
    "light": 0.90,
    "moderate": 1.00,
    "heavy": 0.40,
}

_SEVERITY_WEIGHTS = {
    1: 0.15,
    2: 0.30,
    3: 0.55,
    4: 0.80,
    5: 1.00,
}


def _calculate_age(dob: Optional[date], reference: date) -> Optional[int]:
    if dob is None:
        return None
    years = reference.year - dob.year
    if (reference.month, reference.day) < (dob.month, dob.day):
        years -= 1
    return max(0, years)


def _is_fasting_reading(type_measurement: Optional[str], meal_relation: Optional[str]) -> bool:
    t = (type_measurement or "").strip().lower()
    m = (meal_relation or "").strip().lower()
    return (
        "fasting" in t
        or "before breakfast" in m
        or "fasting" in m
    )


def _in_window(d: Optional[date], start_date: date, end_date: date) -> bool:
    if d is None:
        return False
    return start_date <= d <= end_date


def _bmi_category(bmi: Optional[float]) -> Optional[str]:
    if bmi is None:
        return None
    if bmi < 18.5:
        return "Underweight"
    if bmi < 25.0:
        return "Normal"
    if bmi < 30.0:
        return "Overweight"
    return "Obese"


def _compute_diet_compliance(
    food_records: List[FoodIntake], tracked_days: int
) -> Tuple[Optional[float], float, Dict[str, int]]:
    if not food_records:
        return None, 0.0, {"Light": 0, "Moderate": 0, "Heavy": 0}

    distinct_days = {r.intake_date for r in food_records if r.intake_date is not None}
    logging_rate = round_half_up(min(1.0, len(distinct_days) / max(1, tracked_days)), 4)

    counts = {"Light": 0, "Moderate": 0, "Heavy": 0}
    portion_scores: List[float] = []
    for rec in food_records:
        raw_p = (rec.portion_size or "").strip().lower()
        if raw_p in _PORTION_SCORES:
            portion_scores.append(_PORTION_SCORES[raw_p])
            counts[raw_p.capitalize()] += 1
        else:
            portion_scores.append(0.75)

    portion_balance = plain_sum(portion_scores) / len(portion_scores)
    diet_score = round_half_up(0.50 * logging_rate + 0.50 * portion_balance, 4)
    return diet_score, logging_rate, counts


def _compute_symptom_burden(
    symptom_records: List[Symptom], end_date: date
) -> Tuple[float, bool]:
    if not symptom_records:
        return 0.0, False

    severe_flag = False
    weighted_sum = 0.0
    max_weight = 0.0
    for rec in symptom_records:
        sev = int(rec.severity) if rec.severity is not None else 2
        sev = max(1, min(5, sev))
        if sev >= 5:
            severe_flag = True
        w = _SEVERITY_WEIGHTS[sev]
        days_ago = max(0, (end_date - rec.recorded_date).days) if rec.recorded_date else 0
        recency = 1.0 if days_ago <= 3 else (0.8 if days_ago <= 7 else 0.5)
        contrib = w * recency
        max_weight = max(max_weight, contrib)
        weighted_sum += contrib

    # Combine peak severity (60%) and cumulative frequency burden (40%) into [0, 10]
    freq_component = min(1.0, weighted_sum / 3.0)
    combined_0_1 = min(1.0, 0.60 * max_weight + 0.40 * freq_component)
    return round_half_up(combined_0_1 * 10.0, 2), severe_flag


class ClinicalAnalyticsService:
    @staticmethod
    async def build_user_analytics(
        db: AsyncSession,
        user: Profile,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
    ) -> Dict[str, Any]:
        today = date.today()
        eff_end = end_date or today
        eff_start = start_date or (eff_end - timedelta(days=6))
        if eff_start > eff_end:
            eff_start, eff_end = eff_end, eff_start
        window_days = (eff_end - eff_start).days + 1
        hba1c_lookback_start = eff_end - timedelta(days=90)

        uid = user.id

        # Fetch active (non-deleted) records across all 8 domains
        bs_all = (
            await db.execute(
                select(BloodSugar)
                .where(BloodSugar.user_id == uid, BloodSugar.deleted_at.is_(None))
                .order_by(BloodSugar.date_taken_on.desc(), BloodSugar.time_taken_on.desc(), BloodSugar.created_at.desc())
            )
        ).scalars().all()
        bp_all = (
            await db.execute(
                select(BloodPressure)
                .where(BloodPressure.user_id == uid, BloodPressure.deleted_at.is_(None))
                .order_by(BloodPressure.date_taken_on.desc(), BloodPressure.time_taken_on.desc(), BloodPressure.created_at.desc())
            )
        ).scalars().all()
        fi_all = (
            await db.execute(
                select(FoodIntake)
                .where(FoodIntake.user_id == uid, FoodIntake.deleted_at.is_(None))
                .order_by(FoodIntake.intake_date.desc(), FoodIntake.intake_time.desc(), FoodIntake.created_at.desc())
            )
        ).scalars().all()
        pa_all = (
            await db.execute(
                select(PhysicalActivity)
                .where(PhysicalActivity.user_id == uid, PhysicalActivity.deleted_at.is_(None))
                .order_by(PhysicalActivity.exercise_date.desc(), PhysicalActivity.exercise_time.desc(), PhysicalActivity.created_at.desc())
            )
        ).scalars().all()
        mp_all = (
            await db.execute(
                select(MedicationPrescription)
                .where(
                    MedicationPrescription.user_id == uid,
                    MedicationPrescription.deleted_at.is_(None),
                )
                .order_by(MedicationPrescription.created_at.desc())
            )
        ).scalars().all()
        mi_all = (
            await db.execute(
                select(MedicationIntake)
                .where(MedicationIntake.user_id == uid, MedicationIntake.deleted_at.is_(None))
                .order_by(MedicationIntake.intake_date.desc(), MedicationIntake.intake_time.desc(), MedicationIntake.created_at.desc())
            )
        ).scalars().all()
        bm_all = (
            await db.execute(
                select(BodyMeasurement)
                .where(BodyMeasurement.user_id == uid, BodyMeasurement.deleted_at.is_(None))
                .order_by(BodyMeasurement.measurement_date.desc(), BodyMeasurement.measurement_time.desc(), BodyMeasurement.created_at.desc())
            )
        ).scalars().all()
        sym_all = (
            await db.execute(
                select(Symptom)
                .where(Symptom.user_id == uid, Symptom.deleted_at.is_(None))
                .order_by(Symptom.recorded_date.desc(), Symptom.recorded_time.desc(), Symptom.created_at.desc())
            )
        ).scalars().all()

        # Window filtering (strictly respecting [eff_start, eff_end])
        bs_win = [r for r in bs_all if _in_window(r.date_taken_on, eff_start, eff_end)]
        bp_win = [r for r in bp_all if _in_window(r.date_taken_on, eff_start, eff_end)]
        fi_win = [r for r in fi_all if _in_window(r.intake_date, eff_start, eff_end)]
        pa_win = [r for r in pa_all if _in_window(r.exercise_date, eff_start, eff_end)]
        mi_win = [r for r in mi_all if _in_window(r.intake_date, eff_start, eff_end)]
        bm_win = [r for r in bm_all if _in_window(r.measurement_date, eff_start, eff_end)]
        sym_win = [r for r in sym_all if _in_window(r.recorded_date, eff_start, eff_end)]

        # Segregate HbA1c (90-day clinical window) vs Fasting vs Post-Meal/Random (mg/dL)
        hba1c_records = [
            r
            for r in bs_all
            if is_hba1c_record(r.type_measurement, r.unit)
            and _in_window(r.date_taken_on, hba1c_lookback_start, eff_end)
        ]
        latest_hba1c = round_half_up(float(hba1c_records[0].level), 2) if hba1c_records else None

        fasting_vals: List[float] = []
        postprandial_vals: List[float] = []
        all_glucose_vals: List[float] = []
        for r in bs_win:
            if is_hba1c_record(r.type_measurement, r.unit):
                continue
            mg_dl = normalize_glucose_mgdl(float(r.level), r.unit)
            all_glucose_vals.append(mg_dl)
            if _is_fasting_reading(r.type_measurement, r.meal_relation):
                fasting_vals.append(mg_dl)
            else:
                postprandial_vals.append(mg_dl)

        avg_fasting = round_half_up(plain_sum(fasting_vals) / len(fasting_vals), 1) if fasting_vals else None
        avg_postprandial = (
            round_half_up(plain_sum(postprandial_vals) / len(postprandial_vals), 1)
            if postprandial_vals
            else None
        )
        avg_glucose = (
            round_half_up(plain_sum(all_glucose_vals) / len(all_glucose_vals), 1)
            if all_glucose_vals
            else None
        )

        # Blood Pressure & Heart Rate (pulse)
        avg_sys = round_half_up(sum(r.systolic for r in bp_win) / len(bp_win), 1) if bp_win else None
        avg_dia = round_half_up(sum(r.diastolic for r in bp_win) / len(bp_win), 1) if bp_win else None
        pulses = [r.pulse for r in bp_win if r.pulse is not None]
        latest_pulse = pulses[0] if pulses else None
        avg_pulse = round_half_up(sum(pulses) / len(pulses), 1) if pulses else None

        # BMI (use in-window latest, else latest within 180 days clearly flagged)
        bmi_lookback_start = eff_end - timedelta(days=180)
        bm_recent = bm_win or [
            r for r in bm_all if _in_window(r.measurement_date, bmi_lookback_start, eff_end)
        ]
        latest_bmi = round_half_up(float(bm_recent[0].bmi), 1) if bm_recent else None

        # Medication adherence: Not Applicable (None) if zero active prescriptions
        # or too few days of doses logged to judge it yet
        active_rx = [m for m in mp_all if m.active]
        med = medication_adherence(active_rx, mi_all, eff_start, eff_end)
        med_adherence: Optional[float] = med["adherence"]

        # Physical activity scaled to WHO 150 min/week, over the days the user has been logging it
        activity_days_logged, activity_tracked_days = habit_days(
            [r.exercise_date for r in pa_all], eff_start, eff_end
        )
        activity_ready = activity_days_logged >= HABIT_MIN_DAYS and activity_tracked_days > 0
        total_activity_minutes = sum(int(r.duration_minutes) for r in pa_win)
        who_target_minutes = round_half_up(
            150.0 * ((activity_tracked_days if activity_ready else window_days) / 7.0), 1
        )
        exercise_compliance: Optional[float] = (
            round_half_up(min(1.0, total_activity_minutes / max(1.0, who_target_minutes)), 4)
            if activity_ready
            and (pa_win or len(bs_win) + len(bp_win) + len(fi_win) >= 3)
            else None
        )

        # Diet compliance (logging consistency + Light/Moderate/Heavy portion balance)
        diet_days_logged, diet_tracked_days = habit_days(
            [r.intake_date for r in fi_all], eff_start, eff_end
        )
        diet_score, diet_logging_rate, portion_breakdown = _compute_diet_compliance(
            fi_win, diet_tracked_days
        )
        if diet_days_logged < HABIT_MIN_DAYS:
            diet_score = None

        # Symptom burden (0.0 - 10.0)
        symptom_score_0_10, severe_symptom_flag = _compute_symptom_burden(sym_win, eff_end)

        # Detect acute single-reading excursions so dangerous highs/lows are never averaged away
        acute_flags: List[str] = []
        if all_glucose_vals:
            min_g = min(all_glucose_vals)
            max_g = max(all_glucose_vals)
            if min_g < 54.0:
                acute_flags.append(
                    f"Severe hypoglycemia alert: blood glucose {min_g:.0f} mg/dL (< 54 mg/dL) logged in period."
                )
            elif min_g < 70.0:
                acute_flags.append(
                    f"Hypoglycemia alert: blood glucose {min_g:.0f} mg/dL (< 70 mg/dL) logged in period."
                )
            if max_g >= 300.0:
                acute_flags.append(
                    f"Severe hyperglycemia alert: blood glucose {max_g:.0f} mg/dL (>= 300 mg/dL) logged in period."
                )
        # Look for a severe reading first so a later, milder one cannot hide it
        severe_low = next((r for r in bp_win if r.systolic < 80 or r.diastolic < 50), None)
        mild_low = next((r for r in bp_win if r.systolic < 90 or r.diastolic < 60), None)
        if severe_low is not None:
            acute_flags.append(
                f"Severe hypotension alert: blood pressure {severe_low.systolic}/{severe_low.diastolic} mmHg logged in period."
            )
        elif mild_low is not None:
            acute_flags.append(
                f"Low blood pressure alert: blood pressure {mild_low.systolic}/{mild_low.diastolic} mmHg (< 90/60 mmHg) logged in period."
            )
        for r in bp_win:
            if r.systolic >= 180 or r.diastolic >= 120:
                acute_flags.append(
                    f"Hypertensive crisis alert: blood pressure {r.systolic}/{r.diastolic} mmHg (>= 180/120 mmHg) logged in period."
                )
                break

        # Unified Deterministic Clinical Evaluation
        eval_result = evaluate_clinical_cdri(
            fasting_glucose=avg_fasting,
            postprandial_glucose=avg_postprandial,
            hba1c=latest_hba1c,
            systolic_bp=avg_sys,
            diastolic_bp=avg_dia,
            bmi=latest_bmi,
            medication_adherence=med_adherence,
            dietary_behaviour=diet_score,
            physical_activity=exercise_compliance,
            # None, not 0.0: logging no symptoms must not raise the score. The app does the same.
            reported_symptoms=symptom_score_0_10 if sym_win else None,
            severe_symptom_flag=severe_symptom_flag,
            extra_red_flags=acute_flags,
        )

        # What the score rests on, and how this period compares with the user's own past
        habit_days_logged = {"diet": diet_days_logged, "exercise": activity_days_logged}
        if active_rx:
            habit_days_logged = {"medicationAdherence": med["days_logged"], **habit_days_logged}
        glucose_history = [
            (
                r.date_taken_on,
                normalize_glucose_mgdl(float(r.level), r.unit),
                _is_fasting_reading(r.type_measurement, r.meal_relation),
            )
            for r in bs_all
            if r.date_taken_on is not None and not is_hba1c_record(r.type_measurement, r.unit)
        ]
        basis = build_basis(
            record_dates=(
                [r.date_taken_on for r in bs_all]
                + [r.date_taken_on for r in bp_all]
                + [r.intake_date for r in fi_all]
                + [r.exercise_date for r in pa_all]
                + [r.intake_date for r in mi_all]
                + [r.measurement_date for r in bm_all]
                + [r.recorded_date for r in sym_all]
            ),
            end=eff_end,
            counted=eval_result["sub_risks"],
            habit_days_logged=habit_days_logged,
            # An encouraging trend must never sit next to a safety alert
            trends=[]
            if eval_result["red_flags"]
            else personal_trends(
                fasting=[(d, v) for d, v, is_fasting in glucose_history if is_fasting],
                other_glucose=[(d, v) for d, v, is_fasting in glucose_history if not is_fasting],
                systolic=[
                    (r.date_taken_on, float(r.systolic)) for r in bp_all if r.date_taken_on is not None
                ],
                start=eff_start,
                end=eff_end,
            ),
        )
        if (
            basis["stage"] == "early"
            and eval_result["control_score"] is not None
            and not eval_result["red_flags"]
        ):
            eval_result["rating_label"] = early_rating_label(eval_result["control_score"])

        # Rule-based clinical explanations & recommendations aligned with exact scores
        ds_input = {
            "cdri_score": eval_result["cdri_score"],
            "control_score": eval_result["control_score"],
            "risk_level": eval_result["risk_level"],
            "red_flags": eval_result["red_flags"],
            "probabilities": {},
            "patient_monitoring_summary": {
                "fasting_blood_glucose": avg_fasting or avg_postprandial,
                "hba1c": latest_hba1c,
                "medication_adherence": med_adherence,
                "dietary_behaviour": diet_score,
                "physical_activity": exercise_compliance,
                "blood_pressure": avg_sys,
                "diastolic_bp": avg_dia,
                "bmi": latest_bmi,
                "reported_symptoms": symptom_score_0_10,
            },
        }
        decision_support = (
            generate_recommendations(ds_input)
            if not eval_result["insufficient_data"]
            else {
                "explanations": [
                    "Log at least one blood glucose, HbA1c, or blood pressure reading in this period to calculate your diabetes control score."
                ],
                "recommendations": [
                    {
                        "category": "Getting Started",
                        "priority": "Medium",
                        "action": "Record your fasting blood glucose and blood pressure to establish your personal baseline.",
                        "rationale": "Core vital sign readings are required for accurate clinical scoring.",
                    }
                ],
                "red_flags": eval_result["red_flags"],
            }
        )

        # Daily log counts over last 7 days ending at eff_end (includes ALL 7 daily log types + symptoms)
        daily_counts: List[Dict[str, Any]] = []
        day_buckets: Dict[date, int] = {
            eff_end - timedelta(days=offset): 0 for offset in range(6, -1, -1)
        }
        for d in (
            [r.date_taken_on for r in bs_win]
            + [r.date_taken_on for r in bp_win]
            + [r.intake_date for r in fi_win]
            + [r.exercise_date for r in pa_win]
            + [r.intake_date for r in mi_win]
            + [r.measurement_date for r in bm_win]
            + [r.recorded_date for r in sym_win]
        ):
            if d in day_buckets:
                day_buckets[d] += 1
        for d, cnt in day_buckets.items():
            daily_counts.append({"date": str(d), "weekday": d.strftime("%a"), "count": cnt})

        total_logs = (
            len(bs_win)
            + len(bp_win)
            + len(fi_win)
            + len(pa_win)
            + len(mi_win)
            + len(bm_win)
            + len(sym_win)
        )

        return {
            "period": {
                "start_date": str(eff_start),
                "end_date": str(eff_end),
                "days": window_days,
            },
            "patient_profile": {
                "age": _calculate_age(user.dob, eff_end),
                "sex": user.sex,
                "smoking_status": user.smoking_status,
                "alcohol_consumption": user.alcohol_consumption,
                "bmi": latest_bmi,
                "bmi_category": _bmi_category(latest_bmi),
                "active_prescription_count": len(active_rx),
            },
            "scoring": {
                "insufficient_data": eval_result["insufficient_data"],
                "control_score": eval_result["control_score"],
                "cdri_score": eval_result["cdri_score"],
                "risk_level": eval_result["risk_level"],
                "rating_label": eval_result["rating_label"],
                "completeness": eval_result["completeness"],
                "sub_risks": eval_result["sub_risks"],
                "red_flags": decision_support.get("red_flags", eval_result["red_flags"]),
                "data_gaps": eval_result["data_gaps"],
                "basis": basis,
            },
            "metrics": {
                "glucose": {
                    "count": len(all_glucose_vals),
                    "fasting_avg_mgdl": avg_fasting,
                    "postprandial_avg_mgdl": avg_postprandial,
                    "overall_avg_mgdl": avg_glucose,
                    "latest_mgdl": all_glucose_vals[0] if all_glucose_vals else None,
                    "hba1c_percent": latest_hba1c,
                },
                "blood_pressure": {
                    "count": len(bp_win),
                    "avg_systolic": avg_sys,
                    "avg_diastolic": avg_dia,
                    "latest_systolic": bp_win[0].systolic if bp_win else None,
                    "latest_diastolic": bp_win[0].diastolic if bp_win else None,
                    "latest_pulse": latest_pulse,
                    "avg_pulse": avg_pulse,
                },
                "activity": {
                    "count": len(pa_win),
                    "total_minutes": total_activity_minutes,
                    "who_target_minutes": who_target_minutes,
                    "compliance": exercise_compliance,
                },
                "diet": {
                    "count": len(fi_win),
                    "logging_rate": diet_logging_rate,
                    "compliance": diet_score,
                    "portion_breakdown": portion_breakdown,
                },
                "medication": {
                    "applicable": bool(active_rx),
                    "active_prescriptions": len(active_rx),
                    "doses_taken": med["taken"] if med_adherence is not None else len(mi_win),
                    "expected_doses": med["expected"] if med_adherence is not None else None,
                    "adherence": med_adherence,
                },
                "body": {
                    "count": len(bm_win),
                    "latest_bmi": latest_bmi,
                    "bmi_category": _bmi_category(latest_bmi),
                },
                "symptoms": {
                    "count": len(sym_win),
                    "burden_score_0_10": symptom_score_0_10,
                    "severe_flag": severe_symptom_flag,
                    "recent": [
                        {
                            "name": s.symptom_name,
                            "severity": s.severity,
                            "date": str(s.recorded_date) if s.recorded_date else None,
                        }
                        for s in sym_win[:5]
                    ],
                },
            },
            "total_logs": total_logs,
            "daily_log_counts": daily_counts,
            "explanations": decision_support["explanations"],
            "recommendations": decision_support["recommendations"],
            "ml_feature_vector": {
                "fasting_blood_glucose": avg_fasting or avg_postprandial,
                "hba1c": latest_hba1c
                if latest_hba1c is not None
                else (
                    round_half_up((avg_glucose + 46.7) / 28.7, 2)
                    if avg_glucose is not None
                    else None
                ),
                "hba1c_is_estimated": latest_hba1c is None and avg_glucose is not None,
                "medication_adherence": med_adherence if med_adherence is not None else 1.0,
                "dietary_behaviour": diet_score,
                "physical_activity": exercise_compliance,
                "blood_pressure": avg_sys,
                "diastolic_bp": avg_dia,
                "bmi": latest_bmi,
                "reported_symptoms": symptom_score_0_10,
            },
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
