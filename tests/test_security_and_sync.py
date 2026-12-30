import asyncio
import uuid

import pytest

from app.core.config import settings


def _run(coro):
    return asyncio.run(coro)


async def _register_and_login(client, username: str, password: str = "StrongPass123!"):
    reg = await client.post(
        "/api/v1/auth/register",
        json={"username": username, "password": password, "nickname": username.split("@")[0]},
    )
    assert reg.status_code == 201, reg.text
    login = await client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert login.status_code == 200, login.text
    data = login.json()
    headers = {"Authorization": f"Bearer {data['access_token']}"}
    return data, headers


@pytest.mark.anyio
async def test_unauthenticated_endpoints_rejected(client):
    endpoints = [
        ("GET", "/api/v1/auth/me", None),
        ("GET", "/api/v1/health/blood-sugar/1", None),
        ("POST", "/api/v1/health/blood-sugar", {"level": 110, "unit": "mg/dL"}),
        ("POST", "/api/v1/sync", {"blood_sugar": []}),
        ("POST", "/sync", {"blood_sugar": []}),
        ("POST", "/api/v1/ai/recommendations", {"user_id": 1}),
        ("POST", "/api/v1/ml/user-risk/1", None),
        ("POST", "/ml/user-risk/1", None),
    ]
    for method, url, body in endpoints:
        resp = await client.request(method, url, json=body)
        assert resp.status_code == 401, f"{method} {url} returned {resp.status_code}"


@pytest.mark.anyio
async def test_bola_cross_user_access_blocked(client):
    user_a, headers_a = await _register_and_login(client, "alice@example.com")
    user_b, headers_b = await _register_and_login(client, "bob@example.com")

    # Alice creates a blood sugar reading
    create_resp = await client.post(
        "/api/v1/health/blood-sugar",
        json={"level": 115.0, "unit": "mg/dL", "type_measurement": "Fasting"},
        headers=headers_a,
    )
    assert create_resp.status_code == 201, create_resp.text
    rec_id = create_resp.json()["id"]

    # Bob tries to list, read, update, delete Alice's record -> blocked
    assert (
        await client.get(f"/api/v1/health/blood-sugar/{user_a['user_id']}", headers=headers_b)
    ).status_code == 403
    assert (
        await client.get(f"/api/v1/health/blood-sugar/record/{rec_id}", headers=headers_b)
    ).status_code == 404
    assert (
        await client.put(
            f"/api/v1/health/blood-sugar/{rec_id}",
            json={"level": 250.0, "unit": "mg/dL"},
            headers=headers_b,
        )
    ).status_code == 404
    assert (
        await client.delete(f"/api/v1/health/blood-sugar/{rec_id}", headers=headers_b)
    ).status_code == 404

    # Bob tries to sync / request ML risk / request AI for Alice -> 403
    assert (
        await client.post(
            "/api/v1/sync",
            json={"user_id": user_a["user_id"], "blood_sugar": []},
            headers=headers_b,
        )
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/ml/user-risk/{user_a['user_id']}",
            headers=headers_b,
        )
    ).status_code == 403
    assert (
        await client.post(
            "/api/v1/ai/recommendations",
            json={"user_id": user_a["user_id"]},
            headers=headers_b,
        )
    ).status_code == 403


@pytest.mark.anyio
async def test_refresh_token_and_validation(client):
    token_data, headers = await _register_and_login(client, "carol@example.com")

    # Refresh token issues fresh tokens
    ref = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": token_data["refresh_token"]},
    )
    assert ref.status_code == 200
    assert ref.json()["access_token"] != ""

    # Access token cannot be used as refresh token
    bad_ref = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": token_data["access_token"]},
    )
    assert bad_ref.status_code == 401

    # Invalid BP (diastolic >= systolic) rejected with 422
    bad_bp = await client.post(
        "/api/v1/health/blood-pressure",
        json={"systolic": 80, "diastolic": 120},
        headers=headers,
    )
    assert bad_bp.status_code == 422

    # Food intake preserves portion_size
    food = await client.post(
        "/api/v1/health/food-intake",
        json={
            "food_description": "Oatmeal",
            "meal_type": "Breakfast",
            "portion_size": "Moderate",
            "intake_date": "2026-12-01",
        },
        headers=headers,
    )
    assert food.status_code == 201
    assert food.json()["portion_size"] == "Moderate"


@pytest.mark.anyio
async def test_sync_idempotent_soft_delete_and_12h_time(client):
    user_data, headers = await _register_and_login(client, "dave@example.com")
    bs_uuid = str(uuid.uuid4())
    pa_uuid = str(uuid.uuid4())

    payload = {
        "blood_sugar": [
            {
                "record_uuid": bs_uuid,
                "local_id": 1,
                "blood_sugar_level": 118.0,
                "blood_measurement_unit": "mg/dL",
                "type_measurement": "Fasting",
                "date_taken_on": "2026-12-04",
                "time_taken_on": "2:30 PM",  # 12-hour locale time!
                "sync_status": 0,
            }
        ],
        "physical_activity": [
            {
                "record_uuid": pa_uuid,
                "local_id": 1,
                "exercise_type": "Walking",
                "duration_minutes": 30,
                "exercise_date": "2026-12-04",
                "exercise_time": "7:15 AM",
                "sync_status": 0,
            }
        ],
    }

    # Push twice -> zero duplicates!
    r1 = await client.post("/api/v1/sync", json=payload, headers=headers)
    assert r1.status_code == 200, r1.text
    r2 = await client.post("/api/v1/sync", json=payload, headers=headers)
    assert r2.status_code == 200, r2.text

    body = r2.json()
    assert len(body["server_data"]["blood_sugar"]) == 1
    assert body["server_data"]["blood_sugar"][0]["time_taken_on"] == "14:30:00"
    assert len(body["server_data"]["physical_activity"]) == 1
    assert body["server_data"]["physical_activity"][0]["exercise_time"] == "07:15:00"

    # Soft delete via sync_status == 2 -> never resurrects!
    del_payload = {
        "blood_sugar": [
            {
                "record_uuid": bs_uuid,
                "local_id": 1,
                "sync_status": 2,
            }
        ]
    }
    r3 = await client.post("/api/v1/sync", json=del_payload, headers=headers)
    assert r3.status_code == 200
    assert r3.json()["deleted_ids"]["blood_sugar"] == [1]
    assert len(r3.json()["server_data"]["blood_sugar"]) == 0


@pytest.mark.anyio
async def test_profile_update_pagination_bounds_and_soft_delete_exclusion(client):
    user_data, headers = await _register_and_login(client, "erin@example.com")
    uid = user_data["user_id"]

    # 1. Profile update via PUT /api/v1/auth/me persists lifestyle fields
    upd = await client.put(
        "/api/v1/auth/me",
        json={
            "nickname": "Erin Updated",
            "sex": "Female",
            "smoking_status": "Never Smoked",
            "alcohol_consumption": "Occasionally",
        },
        headers=headers,
    )
    assert upd.status_code == 200, upd.text
    me = await client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["nickname"] == "Erin Updated"
    assert me.json()["sex"] == "Female"
    assert me.json()["smoking_status"] == "Never Smoked"

    # 2. Pagination limit > 200 is rejected (prevents unbounded query DoS)
    too_many = await client.get(
        f"/api/v1/health/blood-sugar/{uid}?limit=500", headers=headers
    )
    assert too_many.status_code == 422

    # 3. Soft delete removes record from both CRUD list and clinical analytics
    created = await client.post(
        "/api/v1/health/blood-sugar",
        json={"level": 122.0, "unit": "mg/dL", "type_measurement": "Fasting"},
        headers=headers,
    )
    assert created.status_code == 201
    rec_id = created.json()["id"]

    deleted = await client.delete(
        f"/api/v1/health/blood-sugar/{rec_id}", headers=headers
    )
    assert deleted.status_code == 204

    listed = await client.get(f"/api/v1/health/blood-sugar/{uid}", headers=headers)
    assert listed.status_code == 200
    assert listed.json() == []

    summary = await client.get("/api/v1/analytics/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["scoring"]["insufficient_data"] is True


@pytest.mark.anyio
async def test_login_limit_is_per_visitor_and_ignores_faked_addresses(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    monkeypatch.setattr(settings, "CLIENT_IP_HEADER", "CF-Connecting-IP")

    async def login(address, faked):
        reply = await client.post(
            "/api/v1/auth/login",
            json={"username": "nobody@example.com", "password": "wrong"},
            headers={"CF-Connecting-IP": address, "X-Forwarded-For": faked},
        )
        return reply.status_code

    results = [await login("203.0.113.1", f"10.0.0.{i}") for i in range(21)]
    assert results == [401] * 20 + [429]
    assert await login("203.0.113.2", "10.0.0.1") == 401
