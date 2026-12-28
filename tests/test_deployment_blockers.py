"""Regression tests for problems that blocked the first test deployment."""

import uuid
from datetime import date

import pytest
from sqlalchemy.exc import OperationalError

from app.services.sync_service import SyncDataService

TODAY = date.today().isoformat()


async def _login(client, username):
    creds = {"username": username, "password": "StrongPass123!"}
    assert (await client.post("/api/v1/auth/register", json=creds)).status_code == 201
    token = (await client.post("/api/v1/auth/login", json=creds)).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def _sync(client, headers, **payload):
    return await client.post("/api/v1/sync", json=payload, headers=headers)


def _bp(systolic, diastolic, local_id, at="08:00:00"):
    return {
        "record_uuid": str(uuid.uuid4()),
        "local_id": local_id,
        "systolic": systolic,
        "diastolic": diastolic,
        "date_taken_on": TODAY,
        "time_taken_on": at,
    }


@pytest.mark.anyio
async def test_one_refused_record_does_not_block_the_rest(client):
    first = await _login(client, "first@example.com")
    second = await _login(client, "second@example.com")
    taken = _bp(120, 80, 1)
    await _sync(client, first, blood_pressure=[taken])

    med_uuid = str(uuid.uuid4())
    resp = await _sync(
        client,
        second,
        # `taken` breaks the UNIQUE constraint on record_uuid
        blood_pressure=[_bp(121, 81, 2), taken, _bp(122, 82, 3)],
        medication_prescriptions=[
            {"prescription_uuid": med_uuid, "local_id": 7, "medication_name": "Metformin",
             "medication_type": "Tablet", "dosage": "500 mg", "frequency": 2}
        ],
        medication_intake=[
            {"intake_uuid": str(uuid.uuid4()), "local_id": 8, "prescription_uuid": med_uuid,
             "dosage_taken": "500 mg", "session": "Morning", "intake_date": TODAY,
             "intake_time": "08:00:00"}
        ],
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert sorted(body["synced_ids"]["blood_pressure"]) == [2, 3]
    assert body["rejected"] == {
        "blood_pressure": [{"local_id": 1, "record_uuid": taken["record_uuid"]}]
    }
    stored = body["server_data"]
    assert sorted(r["systolic"] for r in stored["blood_pressure"]) == [121, 122]
    # The intake still points at its prescription even though the batch was split
    assert stored["medication_intake"][0]["medication_id"] == stored["medication_prescriptions"][0]["id"]


@pytest.mark.anyio
async def test_values_the_database_cannot_hold_are_rejected_and_reported(client):
    headers = await _login(client, "typo@example.com")
    resp = await _sync(
        client,
        headers,
        body_measurements=[
            {"local_id": 1, "height_cm": 100, "weight_kg": 150, "measurement_date": TODAY},
            {"local_id": 2, "height_cm": 170, "weight_kg": 70, "measurement_date": TODAY},
        ],
        blood_sugar=[{"local_id": 3, "level": 1100, "unit": "mg/dL", "date_taken_on": TODAY}],
    )
    body = resp.json()
    assert body["synced_ids"]["body_measurements"] == [2]
    assert [r["local_id"] for r in body["rejected"]["body_measurements"]] == [1]
    assert [r["local_id"] for r in body["rejected"]["blood_sugar"]] == [3]


@pytest.mark.anyio
async def test_database_outage_fails_the_sync_instead_of_dropping_records(client, monkeypatch):
    headers = await _login(client, "outage@example.com")
    calls = []

    async def _down(*args, **kwargs):
        calls.append(1)
        raise OperationalError("INSERT", {}, Exception("server closed the connection"))

    monkeypatch.setattr(SyncDataService, "_apply_batch", staticmethod(_down))
    resp = await _sync(client, headers, blood_pressure=[_bp(120, 80, 1), _bp(121, 81, 2)])
    assert resp.status_code == 500
    assert len(calls) == 1  # not mistaken for bad data and retried in halves


@pytest.mark.anyio
async def test_new_device_receives_every_record(client):
    headers = await _login(client, "history@example.com")
    await _sync(client, headers, blood_pressure=[_bp(120, 78, i) for i in range(620)])
    fresh = (await _sync(client, headers)).json()
    assert len(fresh["server_data"]["blood_pressure"]) == 620


@pytest.mark.anyio
async def test_severe_low_blood_pressure_is_not_hidden_by_a_milder_reading(client):
    headers = await _login(client, "hypotension@example.com")
    await _sync(
        client,
        headers,
        blood_pressure=[_bp(70, 40, 1, "08:00:00"), _bp(88, 58, 2, "12:00:00"), _bp(120, 78, 3, "18:00:00")],
    )
    summary = (await client.get("/api/v1/analytics/summary", headers=headers)).json()
    flags = summary["scoring"]["red_flags"]
    assert any("Severe hypotension" in f and "70/40" in f for f in flags), flags
