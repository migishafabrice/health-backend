"""
How well DiaCare knows a user, and what it can fairly say from their records so far.

The app has the same rules in `lib/services/personal_learning.dart`; change both together,
or the dashboard and the AI Coach will show different scores.
"""

from datetime import date, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

from diacare_ml.cdri.cdri_calculator import plain_sum, round_half_up

# A habit is judged only after records on this many different days
HABIT_MIN_DAYS = 3
# Days of records needed before the app is familiar with the user's routine
FAMILIAR_DAYS = 14
HISTORY_DAYS = 90
# "Your usual" is the average of this many days before the selected period
USUAL_DAYS = 30

INDICATOR_LABELS = {
    "glucose": "blood sugar",
    "hba1c": "HbA1c",
    "blood_pressure": "blood pressure",
    "medication_adherence": "medication",
    "physical_activity": "activity",
    "dietary_behaviour": "meals",
    "bmi": "BMI",
    "reported_symptoms": "symptoms",
}


def habit_days(dates: Iterable[Optional[date]], start: date, end: date) -> Tuple[int, int]:
    """
    Returns (different days logged so far, days to judge the habit over).

    Days before the first record are not held against the user, and neither is the
    last day of the period while nothing is logged on it: it may not be over yet.
    """
    logged = {d for d in dates if d is not None and d <= end}
    if not logged:
        return 0, 0
    begin = max(start, min(logged))
    return len(logged), (end - begin).days + (1 if end in logged else 0)


def medication_adherence(
    active_prescriptions: Sequence[Any], intakes: Sequence[Any], start: date, end: date
) -> Dict[str, Any]:
    """Doses logged against doses expected, each medicine counted from its own first dose."""
    taken_total = expected_total = days_logged = 0
    for rx in active_prescriptions:
        dates = [
            i.intake_date
            for i in intakes
            if i.medication_id == rx.id and i.intake_date is not None and i.intake_date <= end
        ]
        days = len(set(dates))
        days_logged = max(days_logged, days)
        if days < HABIT_MIN_DAYS:
            continue
        frequency = max(1, int(rx.frequency))
        begin = max(start, min(dates))
        # On the last day only the doses already logged are expected
        expected = frequency * (end - begin).days + min(frequency, dates.count(end))
        taken_total += min(expected, sum(1 for d in dates if d >= start))
        expected_total += expected
    return {
        "adherence": round_half_up(taken_total / expected_total, 4) if expected_total else None,
        "taken": taken_total,
        "expected": expected_total,
        "days_logged": days_logged,
    }


def early_rating_label(control_score: int) -> str:
    """Rating for a score that rests on very few days, so it does not sound final."""
    if control_score >= 70:
        return "Good So Far"
    if control_score >= 46:
        return "Fair So Far"
    return "Needs Attention"


def _trend(
    label: str,
    unit: str,
    readings: Sequence[Tuple[date, float]],
    start: date,
    end: date,
    target: Tuple[float, float],
    min_change: float,
) -> Optional[Dict[str, str]]:
    """Compares the period with the user's own earlier readings."""
    usual_start = start - timedelta(days=USUAL_DAYS)
    now = [(d, v) for d, v in readings if start <= d <= end]
    before = [(d, v) for d, v in readings if usual_start <= d < start]
    if min(len({d for d, _ in now}), len({d for d, _ in before})) < HABIT_MIN_DAYS:
        return None

    average = plain_sum(v for _, v in now) / len(now)
    usual = plain_sum(v for _, v in before) / len(before)

    def off_target(v: float) -> float:
        return max(target[0] - v, v - target[1], 0.0)

    text = f"{label} averages {int(average + 0.5)} {unit}"
    usual_text = f"your usual {int(usual + 0.5)}"
    if off_target(average) == 0 and off_target(usual) == 0:
        return {"direction": "steady", "text": f"{text}, within target like {usual_text}."}
    if abs(average - usual) < min_change:
        return {"direction": "steady", "text": f"{text}, close to {usual_text}."}
    if off_target(average) < off_target(usual):
        return {
            "direction": "improving",
            "text": f"{text}, closer to target than {usual_text}. If this continues, your score is likely to rise.",
        }
    return {
        "direction": "worsening",
        "text": f"{text}, further from target than {usual_text}. If this continues, your score is likely to drop.",
    }


def personal_trends(
    fasting: Sequence[Tuple[date, float]],
    other_glucose: Sequence[Tuple[date, float]],
    systolic: Sequence[Tuple[date, float]],
    start: date,
    end: date,
) -> List[Dict[str, str]]:
    found = [
        _trend("Fasting blood sugar", "mg/dL", fasting, start, end, (80, 130), 10),
        _trend("Blood sugar after meals", "mg/dL", other_glucose, start, end, (70, 180), 10),
        _trend("Upper blood pressure", "mmHg", systolic, start, end, (90, 130), 5),
    ]
    return [t for t in found if t is not None]


def build_basis(
    record_dates: Iterable[Optional[date]],
    end: date,
    counted: Iterable[str],
    habit_days_logged: Dict[str, int],
    trends: List[Dict[str, str]],
) -> Dict[str, Any]:
    """What the score rests on, in words the user can follow."""
    oldest = end - timedelta(days=HISTORY_DAYS - 1)
    days = {d for d in record_dates if d is not None and oldest <= d <= end}

    # Today may not be logged yet, so a streak can also end yesterday
    day = end if end in days else end - timedelta(days=1)
    streak = 0
    while day in days:
        streak += 1
        day -= timedelta(days=1)

    n = len(days)
    if n < HABIT_MIN_DAYS:
        stage = "early"
        note = (
            f"Early estimate from {n} day{'' if n == 1 else 's'} of records. "
            "It will become more accurate as you keep logging."
        )
    elif n < FAMILIAR_DAYS:
        stage = "learning"
        note = f"Based on {n} days of records. DiaCare is still learning your routine."
    else:
        stage = "familiar"
        note = f"Based on {n} days of records. DiaCare is now familiar with your routine."

    return {
        "stage": stage,
        "daysRecorded": n,
        "streakDays": streak,
        "note": note,
        "counted": [INDICATOR_LABELS[k] for k in INDICATOR_LABELS if k in set(counted)],
        "learning": [
            {"area": area, "daysLogged": logged, "daysNeeded": HABIT_MIN_DAYS}
            for area, logged in habit_days_logged.items()
            if logged < HABIT_MIN_DAYS
        ],
        "trends": trends,
    }
