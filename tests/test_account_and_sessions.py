import logging
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select, text, update
from sqlalchemy.exc import IntegrityError

import app.api.v1.auth as auth_module
from app.api.deps import get_db
from app.core.config import settings
from app.core.db import Base
from app.core.log_utils import describe_error
from app.main import app
from app.models.models import AuthSession, PasswordResetCode

API = "/api/v1/auth"
EMAIL = "patient@example.com"
PASSWORD = "StrongPass123!"
NEW_PASSWORD = "EvenStronger456!"


async def _login(client, password=PASSWORD, username=EMAIL):
    return await client.post(f"{API}/login", json={"username": username, "password": password})


async def _register(client, username=EMAIL):
    reply = await client.post(
        f"{API}/register", json={"username": username, "password": PASSWORD}
    )
    assert reply.status_code == 201, reply.text
    return (await _login(client, username=username)).json()


def _bearer(tokens):
    return {"Authorization": f"Bearer {tokens['access_token']}"}


async def _me(client, tokens):
    return (await client.get(f"{API}/me", headers=_bearer(tokens))).status_code


async def _refresh(client, tokens):
    return await client.post(
        f"{API}/refresh", json={"refresh_token": tokens["refresh_token"]}
    )


async def _db(action):
    async for db in app.dependency_overrides[get_db]():
        result = await action(db)
        await db.commit()
        return result


@pytest.fixture
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.test")
    monkeypatch.setattr(settings, "SMTP_FROM", "noreply@test")
    monkeypatch.setattr(
        auth_module, "send_password_reset_email", lambda to, code, minutes: sent.append((to, code))
    )
    return sent


@pytest.mark.anyio
async def test_logout_ends_only_that_session(client):
    phone = await _register(client)
    tablet = (await _login(client)).json()

    reply = await client.post(f"{API}/logout", json={"refresh_token": phone["refresh_token"]})
    assert reply.status_code == 200

    assert await _me(client, phone) == 401
    assert (await _refresh(client, phone)).status_code == 401
    assert await _me(client, tablet) == 200
    # Signing out again, or with a broken token, is harmless
    for token in (phone["refresh_token"], "not-a-real-token"):
        assert (
            await client.post(f"{API}/logout", json={"refresh_token": token})
        ).status_code == 200


@pytest.mark.anyio
async def test_old_refresh_token_works_briefly_then_ends_the_session(client):
    first = await _register(client)
    second = (await _refresh(client, first)).json()

    # The reply was lost, so the app sends the old token again
    retry = await _refresh(client, first)
    assert retry.status_code == 200
    assert (await _refresh(client, retry.json())).status_code == 200

    async def age(db):
        await db.execute(
            update(AuthSession).values(
                rotated_at=datetime.now(timezone.utc) - timedelta(minutes=5)
            )
        )

    await _db(age)
    assert (await _refresh(client, first)).status_code == 401
    assert await _me(client, second) == 401


@pytest.mark.anyio
async def test_change_password_signs_out_other_devices(client):
    phone = await _register(client)
    tablet = (await _login(client)).json()

    wrong = await client.post(
        f"{API}/change-password",
        json={"current_password": "nope", "new_password": NEW_PASSWORD},
        headers=_bearer(phone),
    )
    assert wrong.status_code == 403
    assert await _me(client, tablet) == 200

    changed = await client.post(
        f"{API}/change-password",
        json={"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        headers=_bearer(phone),
    )
    assert changed.status_code == 200
    assert await _me(client, changed.json()) == 200
    assert await _me(client, phone) == 401
    assert await _me(client, tablet) == 401
    assert (await _login(client)).status_code == 401
    assert (await _login(client, NEW_PASSWORD)).status_code == 200


@pytest.mark.anyio
async def test_password_reset_by_email(client, outbox):
    phone = await _register(client)
    known = await client.post(f"{API}/password-reset/request", json={"username": EMAIL})
    unknown = await client.post(
        f"{API}/password-reset/request", json={"username": "nobody@example.com"}
    )
    assert known.status_code == unknown.status_code == 202
    assert known.json() == unknown.json()
    assert [to for to, _ in outbox] == [EMAIL]
    code = outbox[0][1]

    async def confirm(value):
        return await client.post(
            f"{API}/password-reset/confirm",
            json={"username": EMAIL, "code": value, "new_password": NEW_PASSWORD},
        )

    wrong_code = "00000000" if code != "00000000" else "11111111"
    assert (await confirm(wrong_code)).status_code == 400
    assert (await confirm(code)).status_code == 200
    assert (await confirm(code)).status_code == 400  # works once
    assert await _me(client, phone) == 401
    assert (await _login(client, NEW_PASSWORD)).status_code == 200


@pytest.mark.anyio
async def test_reset_codes_resist_guessing(client, outbox):
    await _register(client)
    for _ in range(7):
        await client.post(f"{API}/password-reset/request", json={"username": EMAIL})
    assert len(outbox) == 5  # per account and hour

    async def confirm(value):
        return (
            await client.post(
                f"{API}/password-reset/confirm",
                json={"username": EMAIL, "code": value, "new_password": NEW_PASSWORD},
            )
        ).status_code

    code = outbox[-1][1]
    for _ in range(5):
        assert await confirm("wrong") == 400
    assert await confirm(code) == 400  # locked after five wrong tries

    async def unlock_but_expire(db):
        await db.execute(
            update(PasswordResetCode).values(
                attempts=0, expires_at=datetime.now(timezone.utc) - timedelta(minutes=1)
            )
        )

    await _db(unlock_but_expire)
    assert await confirm(code) == 400


@pytest.mark.anyio
async def test_password_reset_without_email_setup_says_so(client):
    await _register(client)
    reply = await client.post(f"{API}/password-reset/request", json={"username": EMAIL})
    assert reply.status_code == 503
    assert "clinic" in reply.json()["detail"]


@pytest.mark.anyio
async def test_delete_account_removes_every_record_of_that_user_only(client, outbox):
    doomed = await _register(client)
    keeper = await _register(client, "keeper@example.com")
    day, clock = "2026-12-01", "08:00"
    prescription = str(uuid.uuid4())
    records = {
        "blood_pressure": [{"systolic": 120, "diastolic": 80, "date_taken_on": day}],
        "blood_sugar": [{"level": 110, "unit": "mg/dL", "date_taken_on": day}],
        "food_intake": [{"food_description": "Rice", "intake_date": day}],
        "physical_activity": [
            {"exercise_type": "Walk", "duration_minutes": 30, "exercise_date": day, "exercise_time": clock}
        ],
        "body_measurements": [
            {"height_cm": 170, "weight_kg": 70, "bmi": 24.2, "measurement_date": day, "measurement_time": clock}
        ],
        "symptoms": [{"symptom_name": "Headache", "severity": 2, "recorded_date": day}],
    }
    for tokens in (doomed, keeper):
        prescription = str(uuid.uuid4())
        payload = {
            table: [{"local_id": 1, "record_uuid": str(uuid.uuid4()), **row} for row in rows]
            for table, rows in records.items()
        }
        payload["medication_prescriptions"] = [
            {"local_id": 1, "record_uuid": prescription, "prescription_uuid": prescription,
             "medication_name": "Metformin", "medication_type": "Tablet", "dosage": "500mg", "frequency": 2}
        ]
        payload["medication_intake"] = [
            {"local_id": 1, "record_uuid": str(uuid.uuid4()), "medication_id": 1,
             "prescription_uuid": prescription, "dosage_taken": "500mg", "session": "Morning",
             "intake_date": day, "intake_time": clock}
        ]
        synced = await client.post("/api/v1/sync", json=payload, headers=_bearer(tokens))
        assert synced.status_code == 200, synced.text
    await client.post(f"{API}/password-reset/request", json={"username": EMAIL})

    refused = await client.post(
        f"{API}/delete-account", json={"password": "nope"}, headers=_bearer(doomed)
    )
    assert refused.status_code == 403

    async def rows_per_table(db):
        counts = {}
        for table in Base.metadata.sorted_tables:
            owner = table.c.user_id if "user_id" in table.c else table.c.id
            counts[table.name] = {
                name: await db.scalar(
                    select(func.count()).select_from(table).where(owner == tokens["user_id"])
                )
                for name, tokens in (("doomed", doomed), ("keeper", keeper))
            }
        return counts

    before = await _db(rows_per_table)
    assert all(count["doomed"] == 1 for count in before.values()), before

    done = await client.post(
        f"{API}/delete-account", json={"password": PASSWORD}, headers=_bearer(doomed)
    )
    assert done.status_code == 200, done.text
    after = await _db(rows_per_table)
    assert all(count["doomed"] == 0 for count in after.values()), after
    assert {t: c["keeper"] for t, c in after.items()} == {t: c["keeper"] for t, c in before.items()}
    assert await _me(client, doomed) == 401
    assert (await _login(client)).status_code == 401
    assert await _me(client, keeper) == 200


@pytest.mark.anyio
async def test_error_logs_name_the_place_but_not_the_patient(client, caplog):
    async def fail(db):
        try:
            await db.execute(
                text("INSERT INTO profiles (username, password) VALUES (:u, NULL)"),
                {"u": "secret-patient@example.com"},
            )
        except IntegrityError as exc:
            await db.rollback()
            return describe_error(exc)

    description = await _db(fail)
    assert description.startswith("IntegrityError")
    assert "secret-patient" not in description

    try:
        settings._validate_db_schema("not valid!")
    except ValueError as exc:
        assert "at app/core/config.py:" in describe_error(exc)

    with caplog.at_level(logging.INFO):
        assert (await client.get(f"{API}/me")).status_code == 401
    assert "Database session error" not in caplog.text


def test_reset_email_is_encrypted_and_failures_do_not_leak(monkeypatch, caplog):
    import smtplib

    from app.services import email_service

    events = []

    class FakeSmtp:
        def __init__(self, host, port, timeout):
            events.append(("connect", host, port))

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def starttls(self, context):
            events.append(("starttls", context.check_hostname))

        def login(self, username, password):
            events.append(("login", username))

        def send_message(self, message):
            events.append(("send", message["To"], message.get_content()))

    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.test")
    monkeypatch.setattr(settings, "SMTP_FROM", "DiaCare <noreply@test.example>")
    monkeypatch.setattr(settings, "SMTP_USERNAME", "mailer")
    monkeypatch.setattr(smtplib, "SMTP", FakeSmtp)
    email_service.send_password_reset_email(EMAIL, "12345678", 15)
    assert [event[0] for event in events] == ["connect", "starttls", "login", "send"]
    assert events[1][1] is True
    assert events[3][1] == EMAIL and "12345678" in events[3][2]

    # A line break in the address must not add email headers
    events.clear()
    email_service.send_password_reset_email("a@b.c\nBcc: other@example.com", "12345678", 15)
    assert events == []
    assert "could not be sent" in caplog.text
    assert "a@b.c" not in caplog.text and "12345678" not in caplog.text


@pytest.mark.anyio
async def test_sign_up_reports_only_real_duplicates_as_taken(client, monkeypatch):
    await _register(client)
    again = await client.post(f"{API}/register", json={"username": EMAIL, "password": PASSWORD})
    assert again.status_code == 400
    assert again.json()["detail"] == "Username already registered"

    # Another unique value collides, but the name is free
    same = str(uuid.uuid4())
    monkeypatch.setattr("app.models.models.uuid", SimpleNamespace(uuid4=lambda: same))
    await client.post(f"{API}/register", json={"username": "first@example.com", "password": PASSWORD})
    with pytest.raises(IntegrityError):
        await client.post(
            f"{API}/register", json={"username": "second@example.com", "password": PASSWORD}
        )
