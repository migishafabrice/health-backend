"""The same rules are tested in the app in `test/personal_learning_test.dart`."""

from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from app.services.ai_service import GeminiAiService, build_deterministic_analysis
from app.services.clinical_analytics_service import ClinicalAnalyticsService

END = date(2026, 12, 30)


def _ago(days: int) -> date:
    return END - timedelta(days=days)


class _FakeDb:
    """Returns the given rows for the eight queries, in the order the service makes them."""

    def __init__(self, *tables):
        self._tables = iter(tables)

    async def execute(self, _query):
        rows = next(self._tables)
        return SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: rows))


async def _analytics(systolic=None, doses=(), activity=(), window=7):
    systolic = {0: 118} if systolic is None else systolic
    bp = [
        SimpleNamespace(systolic=v, diastolic=74, pulse=None, date_taken_on=_ago(d))
        for d, v in sorted(systolic.items())
    ]
    pa = [SimpleNamespace(duration_minutes=30, exercise_date=_ago(d)) for d in sorted(activity)]
    rx = [SimpleNamespace(id=1, frequency=1, active=True)]
    mi = [SimpleNamespace(medication_id=1, intake_date=_ago(d)) for d in sorted(doses)]
    user = SimpleNamespace(id=1, dob=None, sex=None, smoking_status=None, alcohol_consumption=None)
    return await ClinicalAnalyticsService.build_user_analytics(
        _FakeDb([], bp, [], pa, rx, mi, [], []), user, _ago(window - 1), END
    )


@pytest.mark.anyio
async def test_one_day_of_records_is_an_early_estimate_not_low_adherence():
    analytics = await _analytics(doses=[0])
    scoring = analytics["scoring"]
    assert scoring["basis"]["stage"] == "early"
    assert scoring["rating_label"] == "Good So Far"
    assert "medication_adherence" not in scoring["sub_risks"]
    assert analytics["metrics"]["medication"]["adherence"] is None

    result = build_deterministic_analysis(analytics)
    assert result.confidence.level == "Low"
    assert result.basis.daysRecorded == 1
    [med] = [b for b in result.selfManagement.behaviors if b.area == "medicationAdherence"]
    assert med.status == "notApplicable"
    assert "Good start" in med.guidance

    # The LLM must not be able to call the same habit poor
    merged = GeminiAiService(api_key="")._merge_with_deterministic(
        {
            "summary": "ok",
            "selfManagement": {
                "vitalSigns": [],
                "behaviors": [
                    {
                        "area": "medicationAdherence",
                        "status": "needsImprovement",
                        "guidance": "Low adherence",
                    }
                ],
            },
        },
        result,
        "test-model",
    )
    assert merged.provider == "gemini"
    assert merged.basis == result.basis
    assert [b.guidance for b in merged.selfManagement.behaviors if b.area == med.area] == [
        med.guidance
    ]


@pytest.mark.anyio
async def test_dangerous_reading_still_warns_on_the_first_day():
    scoring = (await _analytics(systolic={0: 190}))["scoring"]
    assert scoring["basis"]["stage"] == "early"
    assert scoring["risk_level"] == "High"
    assert scoring["control_score"] <= 30
    assert scoring["rating_label"] == "Needs Attention"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "doses, taken, expected",
    [
        ([0, 1, 2], 3, 3),  # counted from the first dose, not from a full week
        ([1, 2, 3], 3, 3),  # today is not missed until it is over
        ([3, *range(7, 21)], 1, 6),  # doses missed once the habit is known do count
    ],
)
async def test_adherence_counts_only_days_the_user_was_logging(doses, taken, expected):
    medication = (await _analytics(doses=doses))["metrics"]["medication"]
    assert (medication["doses_taken"], medication["expected_doses"]) == (taken, expected)
    assert medication["adherence"] == round(taken / expected, 4)


@pytest.mark.anyio
async def test_activity_target_scales_with_the_days_logged():
    short = await _analytics(activity=[0, 1, 2])
    long = await _analytics(activity=[0, 20, 40], window=30)
    assert short["metrics"]["activity"]["who_target_minutes"] == 64.3
    assert long["metrics"]["activity"]["who_target_minutes"] == 642.9


@pytest.mark.anyio
@pytest.mark.parametrize(
    "usual, recent, direction",
    [
        (150, 138, "improving"),
        (128, 142, "worsening"),
        (142, 143, "steady"),
        (110, 125, "steady"),
        (150, 185, None),  # never next to a safety alert
    ],
)
async def test_trend_against_own_usual_readings(usual, recent, direction):
    readings = {**{d: recent for d in range(5)}, **{d: usual for d in range(10, 20)}}
    trends = (await _analytics(systolic=readings))["scoring"]["basis"]["trends"]
    assert [t["direction"] for t in trends] == ([direction] if direction else [])
