"""Password reset codes and permanent account deletion."""

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.models import (
    AuthSession,
    BloodPressure,
    BloodSugar,
    BodyMeasurement,
    FoodIntake,
    MedicationIntake,
    MedicationPrescription,
    PasswordResetCode,
    PhysicalActivity,
    Profile,
    Symptom,
)

RESET_CODE_MINUTES = 15
_MAX_ATTEMPTS = 5
_MAX_CODES_PER_HOUR = 5

# Intakes refer to prescriptions, so they go first
_USER_TABLES = (
    MedicationIntake,
    MedicationPrescription,
    BloodPressure,
    BloodSugar,
    FoodIntake,
    PhysicalActivity,
    BodyMeasurement,
    Symptom,
    AuthSession,
    PasswordResetCode,
)


def _hash_code(user_id: int, code: str) -> str:
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        f"password-reset:{user_id}:{code}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


async def create_reset_code(db: AsyncSession, user_id: int) -> Optional[str]:
    """Store a new code and return it, or None if the account asked too often."""
    now = datetime.now(timezone.utc)
    await db.execute(
        delete(PasswordResetCode)
        .where(
            PasswordResetCode.user_id == user_id,
            PasswordResetCode.created_at <= now - timedelta(hours=1),
        )
        .execution_options(synchronize_session=False)
    )
    recent = await db.scalar(
        select(func.count())
        .select_from(PasswordResetCode)
        .where(PasswordResetCode.user_id == user_id)
    )
    code = None
    if (recent or 0) < _MAX_CODES_PER_HOUR:
        code = f"{secrets.randbelow(10**8):08d}"
        db.add(
            PasswordResetCode(
                user_id=user_id,
                code_hash=_hash_code(user_id, code),
                attempts=0,
                created_at=now,
                expires_at=now + timedelta(minutes=RESET_CODE_MINUTES),
            )
        )
    await db.commit()
    return code


async def check_reset_code(db: AsyncSession, user_id: int, code: str) -> bool:
    """Check the newest code. Every try is counted before the code is compared."""
    latest = (
        await db.execute(
            select(PasswordResetCode.id, PasswordResetCode.code_hash)
            .where(PasswordResetCode.user_id == user_id)
            .order_by(PasswordResetCode.id.desc())
            .limit(1)
        )
    ).first()
    if latest is None:
        return False
    counted = await db.execute(
        update(PasswordResetCode)
        .where(
            PasswordResetCode.id == latest.id,
            PasswordResetCode.attempts < _MAX_ATTEMPTS,
            PasswordResetCode.expires_at > datetime.now(timezone.utc),
        )
        .values(attempts=PasswordResetCode.attempts + 1)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    return counted.rowcount == 1 and hmac.compare_digest(
        latest.code_hash, _hash_code(user_id, code)
    )


async def clear_reset_codes(db: AsyncSession, user_id: int) -> None:
    await db.execute(
        delete(PasswordResetCode)
        .where(PasswordResetCode.user_id == user_id)
        .execution_options(synchronize_session=False)
    )


async def delete_account(db: AsyncSession, user_id: int) -> None:
    """Permanently remove the account and every record that belongs to it."""
    for model in _USER_TABLES:
        await db.execute(
            delete(model)
            .where(model.user_id == user_id)
            .execution_options(synchronize_session=False)
        )
    await db.execute(
        delete(Profile)
        .where(Profile.id == user_id)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
