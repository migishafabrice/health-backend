import logging
import uuid as uuid_lib
from datetime import date as date_cls
from datetime import datetime as datetime_cls
from datetime import time as time_cls
from datetime import timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.exc import OperationalError, StatementError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.log_utils import describe_error
from app.models.models import (
    BloodPressure,
    BloodSugar,
    BodyMeasurement,
    FoodIntake,
    MedicationIntake,
    MedicationPrescription,
    PhysicalActivity,
    Symptom,
)
from app.schemas.health import SyncPayload, SyncResponse

logger = logging.getLogger(__name__)


def _valid_uuid(value: Any) -> Optional[str]:
    if not value:
        return None
    try:
        return str(uuid_lib.UUID(str(value).strip()))
    except (ValueError, AttributeError, TypeError):
        return None


def _parse_date(value: Any) -> Optional[date_cls]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime_cls):
        return value.date()
    if isinstance(value, date_cls):
        return value
    val_str = str(value).strip()
    if "T" in val_str:
        val_str = val_str.split("T", 1)[0]
    val_str = val_str.split(" ", 1)[0]
    try:
        return date_cls.fromisoformat(val_str)
    except ValueError:
        for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
            try:
                return datetime_cls.strptime(val_str, fmt).date()
            except ValueError:
                continue
        return None


def _parse_time(value: Any) -> Optional[time_cls]:
    """Parse 24-hour ISO times and 12-hour locale times (e.g., '2:30 PM', '14:30:00')."""
    if value is None or value == "":
        return None
    if isinstance(value, datetime_cls):
        return value.time().replace(tzinfo=None)
    if isinstance(value, time_cls):
        return value.replace(tzinfo=None)

    val_str = str(value).strip()
    if "T" in val_str:
        val_str = val_str.split("T", 1)[1]
    # Remove trailing timezone designators like Z or +02:00 without breaking '2:30 PM'
    if val_str.endswith("Z"):
        val_str = val_str[:-1]
    if "+" in val_str:
        val_str = val_str.split("+", 1)[0]
    val_str = val_str.strip()

    # Handle 'YYYY-MM-DD HH:MM:SS' (only strip leading date prefix if first token looks like a date)
    parts = val_str.split(" ")
    if len(parts) >= 2 and ("-" in parts[0] or "/" in parts[0]):
        val_str = " ".join(parts[1:]).strip()

    # Normalize non-breaking spaces used by some Android locales (e.g. '2:30\u202fPM')
    val_str = val_str.replace("\u202f", " ").replace("\u00a0", " ").strip()

    try:
        return time_cls.fromisoformat(val_str).replace(tzinfo=None)
    except ValueError:
        pass

    for fmt in (
        "%H:%M:%S.%f",
        "%H:%M:%S",
        "%H:%M",
        "%I:%M %p",
        "%I:%M:%S %p",
        "%I:%M%p",
        "%I:%M:%S%p",
    ):
        try:
            return datetime_cls.strptime(val_str.upper(), fmt).time()
        except ValueError:
            continue
    return None


def _parse_datetime_utc(value: Any) -> Optional[datetime_cls]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime_cls):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    val_str = str(value).strip()
    if val_str.endswith("Z"):
        val_str = val_str[:-1] + "+00:00"
    try:
        dt = datetime_cls.fromisoformat(val_str)
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _split_datetime(dt_str: Any) -> Tuple[Optional[date_cls], Optional[time_cls]]:
    if not dt_str or "T" not in str(dt_str):
        return None, None
    date_part, time_part = str(dt_str).split("T", 1)
    return _parse_date(date_part), _parse_time(time_part)


def _is_deleted_item(item: Dict[str, Any]) -> bool:
    return (
        item.get("sync_status") == 2
        or item.get("is_deleted") is True
        or item.get("deleted_at") is not None
    )


def _as_utc(dt: Optional[datetime_cls]) -> Optional[datetime_cls]:
    if dt is None:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _should_apply_update(existing_updated_at: Optional[datetime_cls], client_updated_at: Optional[datetime_cls]) -> bool:
    if client_updated_at is None or existing_updated_at is None:
        return True
    return _as_utc(client_updated_at) >= _as_utc(existing_updated_at)  # type: ignore[operator]


def _index_rows(rows: List[Any], uuid_attr: str) -> Tuple[Dict[str, Any], Dict[int, Any]]:
    by_uuid: Dict[str, Any] = {}
    by_local_id: Dict[int, Any] = {}
    for row in rows:
        u = getattr(row, uuid_attr, None)
        if u:
            by_uuid[str(u)] = row
        lid = getattr(row, "local_id", None)
        if lid is not None and lid not in by_local_id:
            by_local_id[lid] = row
    return by_uuid, by_local_id


def _find_existing(
    by_uuid: Dict[str, Any],
    by_local_id: Dict[int, Any],
    record_uuid: Optional[str],
    local_id: Optional[int],
    uuid_attr: str,
) -> Optional[Any]:
    if record_uuid and record_uuid in by_uuid:
        return by_uuid[record_uuid]
    if local_id is not None and local_id in by_local_id:
        candidate = by_local_id[local_id]
        # Avoid colliding two distinct devices' local_ids if both supply different UUIDs
        cand_uuid = getattr(candidate, uuid_attr, None)
        if not record_uuid or not cand_uuid or str(cand_uuid) == record_uuid:
            return candidate
    return None


# Payload field -> response key. Prescriptions come first so that, when a batch is
# split, they are stored before the intakes that reference them.
_PAYLOAD_FIELDS: Tuple[Tuple[str, str], ...] = (
    ("medication_prescriptions", "medication_prescriptions"),
    ("blood_sugar", "blood_sugar"),
    ("blood_pressure", "blood_pressure"),
    ("food_intake", "food_intake"),
    ("physical_activity", "physical_activity"),
    ("exercises", "physical_activity"),
    ("medication_intake", "medication_intake"),
    ("medication_dosages", "medication_intake"),
    ("body_measurements", "body_measurements"),
    ("symptoms", "symptoms"),
)
_RESULT_KEYS = tuple(dict.fromkeys(key for _, key in _PAYLOAD_FIELDS))
# prescription_uuid is last: on an intake it names the parent prescription
_UUID_FIELDS = ("record_uuid", "intake_uuid", "measurement_uuid", "symptom_uuid", "prescription_uuid")

SyncItem = Tuple[str, Dict[str, Any]]


def _item_uuid(item: Dict[str, Any]) -> Optional[str]:
    for field in _UUID_FIELDS:
        found = _valid_uuid(item.get(field))
        if found:
            return found
    return None


class _SyncOutcome:
    def __init__(self) -> None:
        self.synced_ids: Dict[str, List[int]] = {k: [] for k in _RESULT_KEYS}
        self.synced_uuids: Dict[str, List[str]] = {k: [] for k in _RESULT_KEYS}
        self.deleted_ids: Dict[str, List[int]] = {k: [] for k in _RESULT_KEYS}

    def merge(
        self,
        synced_ids: Dict[str, List[int]],
        synced_uuids: Dict[str, List[str]],
        deleted_ids: Dict[str, List[int]],
    ) -> None:
        for key in _RESULT_KEYS:
            self.synced_ids[key].extend(synced_ids[key])
            self.synced_uuids[key].extend(synced_uuids[key])
            self.deleted_ids[key].extend(deleted_ids[key])

    def rejected(self, items: List[SyncItem]) -> Dict[str, List[Dict[str, Any]]]:
        """Pushed records that were not stored, so the client can tell the user."""
        result: Dict[str, List[Dict[str, Any]]] = {}
        keys = dict(_PAYLOAD_FIELDS)
        for field, item in items:
            key = keys[field]
            local_id, item_uuid = item.get("local_id"), _item_uuid(item)
            if str(local_id) in {str(i) for i in self.synced_ids[key]} or (
                item_uuid and item_uuid in self.synced_uuids[key]
            ):
                continue
            result.setdefault(key, []).append({"local_id": local_id, "record_uuid": item_uuid})
        return result


class SyncDataService:
    @staticmethod
    async def process_sync(
        db: AsyncSession, payload: SyncPayload, user_id: int
    ) -> SyncResponse:
        now_utc = datetime_cls.now(timezone.utc)
        items: List[SyncItem] = [
            (field, item) for field, _ in _PAYLOAD_FIELDS for item in getattr(payload, field)
        ]
        outcome = _SyncOutcome()
        if items:
            await SyncDataService._apply_isolating(db, items, user_id, now_utc, outcome)
        rejected = outcome.rejected(items)
        if rejected:
            logger.warning(
                "Sync rejected records (user_id=%s counts=%s)",
                user_id,
                {k: len(v) for k, v in rejected.items()},
            )
        return await SyncDataService._build_response(
            db, payload, user_id, now_utc, outcome, rejected
        )

    @staticmethod
    async def _apply_isolating(
        db: AsyncSession,
        items: List[SyncItem],
        user_id: int,
        now_utc: datetime_cls,
        outcome: _SyncOutcome,
    ) -> None:
        """
        Store a batch in one transaction. If the database refuses it, split it in half
        and retry, so one bad record is dropped without losing the good ones.
        """
        batch: Dict[str, List[Dict[str, Any]]] = {}
        for field, item in items:
            batch.setdefault(field, []).append(item)
        try:
            applied = await SyncDataService._apply_batch(
                db, SyncPayload(**batch), user_id, now_utc
            )
        except StatementError as exc:
            await db.rollback()
            # Outages are not bad data: fail the request so the client retries later.
            if isinstance(exc, OperationalError) or getattr(exc, "connection_invalidated", False):
                raise
            if len(items) == 1:
                logger.warning(
                    "Database refused %s sync item (user_id=%s local_id=%s err=%s)",
                    items[0][0],
                    user_id,
                    items[0][1].get("local_id"),
                    describe_error(exc),
                )
                return
            middle = len(items) // 2
            for half in (items[:middle], items[middle:]):
                await SyncDataService._apply_isolating(db, half, user_id, now_utc, outcome)
            return
        outcome.merge(*applied)

    @staticmethod
    async def _apply_batch(
        db: AsyncSession, payload: SyncPayload, user_id: int, now_utc: datetime_cls
    ) -> Tuple[Dict[str, List[int]], Dict[str, List[str]], Dict[str, List[int]]]:

        synced_ids: Dict[str, List[int]] = {
            "blood_sugar": [],
            "blood_pressure": [],
            "food_intake": [],
            "physical_activity": [],
            "medication_prescriptions": [],
            "medication_intake": [],
            "body_measurements": [],
            "symptoms": [],
        }
        synced_uuids: Dict[str, List[str]] = {k: [] for k in synced_ids}
        deleted_ids: Dict[str, List[int]] = {k: [] for k in synced_ids}

        # Batch-load existing records for this user (eliminates N+1 queries)
        bs_rows = (
            await db.execute(select(BloodSugar).where(BloodSugar.user_id == user_id))
        ).scalars().all()
        bp_rows = (
            await db.execute(select(BloodPressure).where(BloodPressure.user_id == user_id))
        ).scalars().all()
        fi_rows = (
            await db.execute(select(FoodIntake).where(FoodIntake.user_id == user_id))
        ).scalars().all()
        pa_rows = (
            await db.execute(
                select(PhysicalActivity).where(PhysicalActivity.user_id == user_id)
            )
        ).scalars().all()
        mp_rows = (
            await db.execute(
                select(MedicationPrescription).where(
                    MedicationPrescription.user_id == user_id
                )
            )
        ).scalars().all()
        mi_rows = (
            await db.execute(
                select(MedicationIntake).where(MedicationIntake.user_id == user_id)
            )
        ).scalars().all()
        bm_rows = (
            await db.execute(
                select(BodyMeasurement).where(BodyMeasurement.user_id == user_id)
            )
        ).scalars().all()
        sym_rows = (
            await db.execute(select(Symptom).where(Symptom.user_id == user_id))
        ).scalars().all()

        bs_by_uuid, bs_by_local = _index_rows(bs_rows, "record_uuid")
        bp_by_uuid, bp_by_local = _index_rows(bp_rows, "record_uuid")
        fi_by_uuid, fi_by_local = _index_rows(fi_rows, "record_uuid")
        pa_by_uuid, pa_by_local = _index_rows(pa_rows, "record_uuid")
        mp_by_uuid, mp_by_local = _index_rows(mp_rows, "prescription_uuid")
        mp_by_cloud_id = {row.id: row for row in mp_rows}
        mi_by_uuid, mi_by_local = _index_rows(mi_rows, "intake_uuid")
        bm_by_uuid, bm_by_local = _index_rows(bm_rows, "measurement_uuid")
        sym_by_uuid, sym_by_local = _index_rows(sym_rows, "symptom_uuid")

        # 1. Blood Sugar
        for item in payload.blood_sugar:
            local_id = item.get("local_id")
            rec_uuid = _valid_uuid(item.get("record_uuid"))
            try:
                existing = _find_existing(
                    bs_by_uuid, bs_by_local, rec_uuid, local_id, "record_uuid"
                )
                if _is_deleted_item(item):
                    if existing and existing.deleted_at is None:
                        existing.deleted_at = _parse_datetime_utc(item.get("deleted_at")) or now_utc
                        existing.updated_at = now_utc
                    if local_id is not None:
                        deleted_ids["blood_sugar"].append(int(local_id))
                        synced_ids["blood_sugar"].append(int(local_id))
                    if rec_uuid:
                        synced_uuids["blood_sugar"].append(rec_uuid)
                    continue

                raw_level = item.get("blood_sugar_level")
                if raw_level is None:
                    raw_level = item.get("level")
                if raw_level is None:
                    continue
                level = float(raw_level)
                if not (0.0 < level <= 1000.0):
                    continue

                unit = (item.get("blood_measurement_unit") or item.get("unit") or "mg/dL").strip()
                if unit not in {"mg/dL", "mmol/L", "%"}:
                    unit = "mg/dL"
                meal_relation = item.get("blood_measurement_context") or item.get("meal_relation")
                type_measurement = item.get("type_measurement")
                note = item.get("notes") if item.get("notes") is not None else item.get("note")

                date_taken = _parse_date(item.get("date_taken_on"))
                time_taken = _parse_time(item.get("time_taken_on"))
                d, t = _split_datetime(item.get("blood_measurement_time"))
                date_taken = d or date_taken
                time_taken = t or time_taken
                client_updated = _parse_datetime_utc(item.get("updated_at"))

                if existing:
                    if _should_apply_update(existing.updated_at, client_updated):
                        existing.level = level
                        existing.unit = unit
                        existing.meal_relation = meal_relation
                        existing.type_measurement = type_measurement
                        existing.date_taken_on = date_taken
                        existing.time_taken_on = time_taken
                        existing.note = note
                        existing.deleted_at = None
                        existing.updated_at = now_utc
                    effective_uuid = str(existing.record_uuid)
                else:
                    effective_uuid = rec_uuid or str(uuid_lib.uuid4())
                    bs = BloodSugar(
                        record_uuid=effective_uuid,
                        local_id=local_id,
                        user_id=user_id,
                        level=level,
                        unit=unit,
                        meal_relation=meal_relation,
                        type_measurement=type_measurement,
                        date_taken_on=date_taken,
                        time_taken_on=time_taken,
                        note=note,
                        updated_at=now_utc,
                    )
                    db.add(bs)
                    bs_by_uuid[effective_uuid] = bs
                    if local_id is not None:
                        bs_by_local[int(local_id)] = bs

                if local_id is not None:
                    synced_ids["blood_sugar"].append(int(local_id))
                synced_uuids["blood_sugar"].append(effective_uuid)
            except Exception as exc:
                logger.warning(
                    "Skipped invalid blood_sugar sync item (user_id=%s local_id=%s err=%s)",
                    user_id,
                    local_id,
                    describe_error(exc),
                )

        # 2. Blood Pressure
        for item in payload.blood_pressure:
            local_id = item.get("local_id")
            rec_uuid = _valid_uuid(item.get("record_uuid"))
            try:
                existing = _find_existing(
                    bp_by_uuid, bp_by_local, rec_uuid, local_id, "record_uuid"
                )
                if _is_deleted_item(item):
                    if existing and existing.deleted_at is None:
                        existing.deleted_at = _parse_datetime_utc(item.get("deleted_at")) or now_utc
                        existing.updated_at = now_utc
                    if local_id is not None:
                        deleted_ids["blood_pressure"].append(int(local_id))
                        synced_ids["blood_pressure"].append(int(local_id))
                    if rec_uuid:
                        synced_uuids["blood_pressure"].append(rec_uuid)
                    continue

                if item.get("systolic") is None or item.get("diastolic") is None:
                    continue
                systolic = int(item["systolic"])
                diastolic = int(item["diastolic"])
                if not (40 <= systolic <= 300 and 20 <= diastolic <= 200 and diastolic < systolic):
                    continue

                raw_pulse = item.get("pulse")
                pulse = int(raw_pulse) if raw_pulse is not None and str(raw_pulse) != "" else None
                if pulse is not None and not (20 <= pulse <= 260):
                    pulse = None
                note = item.get("note") if item.get("note") is not None else item.get("notes")
                date_taken = _parse_date(item.get("date_taken_on"))
                time_taken = _parse_time(item.get("time_taken_on"))
                d, t = _split_datetime(item.get("blood_pressure_time"))
                date_taken = d or date_taken
                time_taken = t or time_taken
                client_updated = _parse_datetime_utc(item.get("updated_at"))

                if existing:
                    if _should_apply_update(existing.updated_at, client_updated):
                        existing.systolic = systolic
                        existing.diastolic = diastolic
                        existing.pulse = pulse
                        existing.date_taken_on = date_taken
                        existing.time_taken_on = time_taken
                        existing.note = note
                        existing.deleted_at = None
                        existing.updated_at = now_utc
                    effective_uuid = str(existing.record_uuid)
                else:
                    effective_uuid = rec_uuid or str(uuid_lib.uuid4())
                    bp = BloodPressure(
                        record_uuid=effective_uuid,
                        local_id=local_id,
                        user_id=user_id,
                        systolic=systolic,
                        diastolic=diastolic,
                        pulse=pulse,
                        date_taken_on=date_taken,
                        time_taken_on=time_taken,
                        note=note,
                        updated_at=now_utc,
                    )
                    db.add(bp)
                    bp_by_uuid[effective_uuid] = bp
                    if local_id is not None:
                        bp_by_local[int(local_id)] = bp

                if local_id is not None:
                    synced_ids["blood_pressure"].append(int(local_id))
                synced_uuids["blood_pressure"].append(effective_uuid)
            except Exception as exc:
                logger.warning(
                    "Skipped invalid blood_pressure sync item (user_id=%s local_id=%s err=%s)",
                    user_id,
                    local_id,
                    describe_error(exc),
                )

        # 3. Food Intake
        for item in payload.food_intake:
            local_id = item.get("local_id")
            rec_uuid = _valid_uuid(item.get("record_uuid"))
            try:
                existing = _find_existing(
                    fi_by_uuid, fi_by_local, rec_uuid, local_id, "record_uuid"
                )
                if _is_deleted_item(item):
                    if existing and existing.deleted_at is None:
                        existing.deleted_at = _parse_datetime_utc(item.get("deleted_at")) or now_utc
                        existing.updated_at = now_utc
                    if local_id is not None:
                        deleted_ids["food_intake"].append(int(local_id))
                        synced_ids["food_intake"].append(int(local_id))
                    if rec_uuid:
                        synced_uuids["food_intake"].append(rec_uuid)
                    continue

                food_desc = (item.get("food_description") or "").strip()
                if not food_desc:
                    continue
                intake_date = (
                    _parse_date(item.get("intake_date"))
                    or _parse_date(item.get("date"))
                    or date_cls.today()
                )
                intake_time = _parse_time(item.get("intake_time")) or _parse_time(item.get("time"))
                client_updated = _parse_datetime_utc(item.get("updated_at"))

                if existing:
                    if _should_apply_update(existing.updated_at, client_updated):
                        existing.food_description = food_desc
                        existing.quantity = item.get("quantity")
                        existing.calories = item.get("calories")
                        existing.meal_type = item.get("meal_type")
                        existing.portion_size = item.get("portion_size")
                        existing.intake_date = intake_date
                        existing.intake_time = intake_time
                        existing.note = item.get("note")
                        existing.deleted_at = None
                        existing.updated_at = now_utc
                    effective_uuid = str(existing.record_uuid)
                else:
                    effective_uuid = rec_uuid or str(uuid_lib.uuid4())
                    food = FoodIntake(
                        record_uuid=effective_uuid,
                        local_id=local_id,
                        user_id=user_id,
                        food_description=food_desc,
                        quantity=item.get("quantity"),
                        calories=item.get("calories"),
                        meal_type=item.get("meal_type"),
                        portion_size=item.get("portion_size"),
                        intake_date=intake_date,
                        intake_time=intake_time,
                        note=item.get("note"),
                        updated_at=now_utc,
                    )
                    db.add(food)
                    fi_by_uuid[effective_uuid] = food
                    if local_id is not None:
                        fi_by_local[int(local_id)] = food

                if local_id is not None:
                    synced_ids["food_intake"].append(int(local_id))
                synced_uuids["food_intake"].append(effective_uuid)
            except Exception as exc:
                logger.warning(
                    "Skipped invalid food_intake sync item (user_id=%s local_id=%s err=%s)",
                    user_id,
                    local_id,
                    describe_error(exc),
                )

        # 4. Physical Activity
        for item in payload.physical_activity + payload.exercises:
            local_id = item.get("local_id")
            rec_uuid = _valid_uuid(item.get("record_uuid"))
            try:
                existing = _find_existing(
                    pa_by_uuid, pa_by_local, rec_uuid, local_id, "record_uuid"
                )
                if _is_deleted_item(item):
                    if existing and existing.deleted_at is None:
                        existing.deleted_at = _parse_datetime_utc(item.get("deleted_at")) or now_utc
                        existing.updated_at = now_utc
                    if local_id is not None:
                        deleted_ids["physical_activity"].append(int(local_id))
                        synced_ids["physical_activity"].append(int(local_id))
                    if rec_uuid:
                        synced_uuids["physical_activity"].append(rec_uuid)
                    continue

                exercise_type = (item.get("exercise_type") or item.get("type") or "").strip()
                raw_duration = item.get("duration_minutes")
                if raw_duration is None:
                    raw_duration = item.get("duration")
                if not exercise_type or raw_duration is None:
                    continue
                duration = int(raw_duration)
                if not (1 <= duration <= 1440):
                    continue

                exercise_date = _parse_date(item.get("exercise_date")) or date_cls.today()
                exercise_time = _parse_time(item.get("exercise_time")) or time_cls(0, 0)
                d, t = _split_datetime(item.get("activity_time") or item.get("exercise_datetime"))
                exercise_date = d or exercise_date
                exercise_time = t or exercise_time
                client_updated = _parse_datetime_utc(item.get("updated_at"))

                if existing:
                    if _should_apply_update(existing.updated_at, client_updated):
                        existing.exercise_type = exercise_type
                        existing.intensity_level = item.get("intensity_level") or item.get("intensity")
                        existing.duration_minutes = duration
                        existing.exercise_time = exercise_time
                        existing.calories_burned = item.get("calories_burned")
                        existing.exercise_date = exercise_date
                        existing.note = item.get("note")
                        existing.deleted_at = None
                        existing.updated_at = now_utc
                    effective_uuid = str(existing.record_uuid)
                else:
                    effective_uuid = rec_uuid or str(uuid_lib.uuid4())
                    pa = PhysicalActivity(
                        record_uuid=effective_uuid,
                        local_id=local_id,
                        user_id=user_id,
                        exercise_type=exercise_type,
                        intensity_level=item.get("intensity_level") or item.get("intensity"),
                        duration_minutes=duration,
                        exercise_time=exercise_time,
                        calories_burned=item.get("calories_burned"),
                        exercise_date=exercise_date,
                        note=item.get("note"),
                        updated_at=now_utc,
                    )
                    db.add(pa)
                    pa_by_uuid[effective_uuid] = pa
                    if local_id is not None:
                        pa_by_local[int(local_id)] = pa

                if local_id is not None:
                    synced_ids["physical_activity"].append(int(local_id))
                synced_uuids["physical_activity"].append(effective_uuid)
            except Exception as exc:
                logger.warning(
                    "Skipped invalid physical_activity sync item (user_id=%s local_id=%s err=%s)",
                    user_id,
                    local_id,
                    describe_error(exc),
                )

        # 5. Medication Prescriptions (flushed before intakes so cloud IDs resolve cleanly)
        for item in payload.medication_prescriptions:
            local_id = item.get("local_id")
            rec_uuid = _valid_uuid(item.get("prescription_uuid") or item.get("record_uuid"))
            try:
                existing = _find_existing(
                    mp_by_uuid, mp_by_local, rec_uuid, local_id, "prescription_uuid"
                )
                if _is_deleted_item(item):
                    if existing and existing.deleted_at is None:
                        existing.deleted_at = _parse_datetime_utc(item.get("deleted_at")) or now_utc
                        existing.active = False
                        existing.updated_at = now_utc
                    if local_id is not None:
                        deleted_ids["medication_prescriptions"].append(int(local_id))
                        synced_ids["medication_prescriptions"].append(int(local_id))
                    if rec_uuid:
                        synced_uuids["medication_prescriptions"].append(rec_uuid)
                    continue

                med_name = (item.get("medication_name") or item.get("name") or "").strip()
                dosage = str(item.get("dosage") or "").strip()
                raw_freq = item.get("frequency")
                if not med_name or not dosage or raw_freq is None:
                    continue
                freq = int(raw_freq)
                if not (1 <= freq <= 24):
                    continue
                client_updated = _parse_datetime_utc(item.get("updated_at"))

                if existing:
                    if _should_apply_update(existing.updated_at, client_updated):
                        existing.medication_name = med_name
                        existing.medication_type = (
                            item.get("medication_type") or item.get("type") or "Other"
                        )
                        existing.dosage = dosage
                        existing.frequency = freq
                        existing.note = item.get("note")
                        existing.active = bool(item.get("active", True))
                        existing.deleted_at = None
                        existing.updated_at = now_utc
                    effective_uuid = str(existing.prescription_uuid)
                else:
                    effective_uuid = rec_uuid or str(uuid_lib.uuid4())
                    mp = MedicationPrescription(
                        prescription_uuid=effective_uuid,
                        local_id=local_id,
                        user_id=user_id,
                        medication_name=med_name,
                        medication_type=item.get("medication_type") or item.get("type") or "Other",
                        dosage=dosage,
                        frequency=freq,
                        note=item.get("note"),
                        active=bool(item.get("active", True)),
                        updated_at=now_utc,
                    )
                    db.add(mp)
                    mp_by_uuid[effective_uuid] = mp
                    if local_id is not None:
                        mp_by_local[int(local_id)] = mp

                if local_id is not None:
                    synced_ids["medication_prescriptions"].append(int(local_id))
                synced_uuids["medication_prescriptions"].append(effective_uuid)
            except Exception as exc:
                logger.warning(
                    "Skipped invalid medication_prescription sync item (user_id=%s local_id=%s err=%s)",
                    user_id,
                    local_id,
                    describe_error(exc),
                )

        # Flush prescriptions so newly created ones get cloud primary keys before intakes link to them
        await db.flush()
        for row in mp_by_uuid.values():
            if row.id is not None:
                mp_by_cloud_id[row.id] = row

        # 6. Medication Intake
        for item in payload.medication_intake + payload.medication_dosages:
            local_id = item.get("local_id")
            rec_uuid = _valid_uuid(item.get("intake_uuid") or item.get("record_uuid"))
            try:
                existing = _find_existing(
                    mi_by_uuid, mi_by_local, rec_uuid, local_id, "intake_uuid"
                )
                if _is_deleted_item(item):
                    if existing and existing.deleted_at is None:
                        existing.deleted_at = _parse_datetime_utc(item.get("deleted_at")) or now_utc
                        existing.updated_at = now_utc
                    if local_id is not None:
                        deleted_ids["medication_intake"].append(int(local_id))
                        synced_ids["medication_intake"].append(int(local_id))
                    if rec_uuid:
                        synced_uuids["medication_intake"].append(rec_uuid)
                    continue

                dosage_taken = str(item.get("dosage_taken") or item.get("dosage") or "").strip()
                session_val = str(item.get("session") or item.get("time_of_day") or "").strip()
                if not dosage_taken or not session_val:
                    continue

                intake_date = _parse_date(item.get("intake_date")) or date_cls.today()
                intake_time = _parse_time(item.get("intake_time")) or time_cls(0, 0)
                d, t = _split_datetime(item.get("dosage_datetime"))
                intake_date = d or intake_date
                intake_time = t or intake_time

                # Safely resolve owned MedicationPrescription (never allow cross-user FK)
                resolved_med_id: Optional[int] = None
                p_uuid = _valid_uuid(item.get("prescription_uuid"))
                local_med_id = item.get("local_medication_id")
                raw_med_id = item.get("medication_id")
                if p_uuid and p_uuid in mp_by_uuid:
                    resolved_med_id = mp_by_uuid[p_uuid].id
                elif local_med_id is not None and int(local_med_id) in mp_by_local:
                    resolved_med_id = mp_by_local[int(local_med_id)].id
                elif raw_med_id is not None and int(raw_med_id) in mp_by_cloud_id:
                    resolved_med_id = mp_by_cloud_id[int(raw_med_id)].id
                elif raw_med_id is not None and int(raw_med_id) in mp_by_local:
                    resolved_med_id = mp_by_local[int(raw_med_id)].id

                client_updated = _parse_datetime_utc(item.get("updated_at"))

                if existing:
                    if _should_apply_update(existing.updated_at, client_updated):
                        existing.medication_id = resolved_med_id or existing.medication_id
                        existing.local_medication_id = local_med_id
                        existing.dosage_taken = dosage_taken
                        existing.session = session_val
                        existing.intake_date = intake_date
                        existing.intake_time = intake_time
                        existing.note = item.get("note")
                        existing.deleted_at = None
                        existing.updated_at = now_utc
                    effective_uuid = str(existing.intake_uuid)
                else:
                    effective_uuid = rec_uuid or str(uuid_lib.uuid4())
                    mi = MedicationIntake(
                        intake_uuid=effective_uuid,
                        local_id=local_id,
                        user_id=user_id,
                        medication_id=resolved_med_id,
                        local_medication_id=local_med_id if local_med_id is not None else raw_med_id,
                        dosage_taken=dosage_taken,
                        session=session_val,
                        intake_date=intake_date,
                        intake_time=intake_time,
                        note=item.get("note"),
                        updated_at=now_utc,
                    )
                    db.add(mi)
                    mi_by_uuid[effective_uuid] = mi
                    if local_id is not None:
                        mi_by_local[int(local_id)] = mi

                if local_id is not None:
                    synced_ids["medication_intake"].append(int(local_id))
                synced_uuids["medication_intake"].append(effective_uuid)
            except Exception as exc:
                logger.warning(
                    "Skipped invalid medication_intake sync item (user_id=%s local_id=%s err=%s)",
                    user_id,
                    local_id,
                    describe_error(exc),
                )

        # 7. Body Measurements
        for item in payload.body_measurements:
            local_id = item.get("local_id")
            rec_uuid = _valid_uuid(item.get("measurement_uuid") or item.get("record_uuid"))
            try:
                existing = _find_existing(
                    bm_by_uuid, bm_by_local, rec_uuid, local_id, "measurement_uuid"
                )
                if _is_deleted_item(item):
                    if existing and existing.deleted_at is None:
                        existing.deleted_at = _parse_datetime_utc(item.get("deleted_at")) or now_utc
                        existing.updated_at = now_utc
                    if local_id is not None:
                        deleted_ids["body_measurements"].append(int(local_id))
                        synced_ids["body_measurements"].append(int(local_id))
                    if rec_uuid:
                        synced_uuids["body_measurements"].append(rec_uuid)
                    continue

                raw_h = item.get("height_cm") if item.get("height_cm") is not None else item.get("height")
                raw_w = item.get("weight_kg") if item.get("weight_kg") is not None else item.get("weight")
                if raw_h is None or raw_w is None:
                    continue
                height = float(raw_h)
                weight = float(raw_w)
                if not (40.0 <= height <= 260.0 and 10.0 <= weight <= 400.0):
                    continue
                bmi = round(weight / ((height / 100.0) ** 2), 2)
                if bmi >= 100.0:  # beyond NUMERIC(4, 2); a height or weight typo
                    continue

                measurement_date = (
                    _parse_date(item.get("measurement_date") or item.get("date"))
                    or date_cls.today()
                )
                measurement_time = (
                    _parse_time(item.get("measurement_time") or item.get("time"))
                    or time_cls(0, 0)
                )
                client_updated = _parse_datetime_utc(item.get("updated_at"))

                if existing:
                    if _should_apply_update(existing.updated_at, client_updated):
                        existing.height_cm = height
                        existing.weight_kg = weight
                        existing.bmi = bmi
                        existing.measurement_date = measurement_date
                        existing.measurement_time = measurement_time
                        existing.note = item.get("note")
                        existing.deleted_at = None
                        existing.updated_at = now_utc
                    effective_uuid = str(existing.measurement_uuid)
                else:
                    effective_uuid = rec_uuid or str(uuid_lib.uuid4())
                    bm = BodyMeasurement(
                        measurement_uuid=effective_uuid,
                        local_id=local_id,
                        user_id=user_id,
                        height_cm=height,
                        weight_kg=weight,
                        bmi=bmi,
                        measurement_date=measurement_date,
                        measurement_time=measurement_time,
                        note=item.get("note"),
                        updated_at=now_utc,
                    )
                    db.add(bm)
                    bm_by_uuid[effective_uuid] = bm
                    if local_id is not None:
                        bm_by_local[int(local_id)] = bm

                if local_id is not None:
                    synced_ids["body_measurements"].append(int(local_id))
                synced_uuids["body_measurements"].append(effective_uuid)
            except Exception as exc:
                logger.warning(
                    "Skipped invalid body_measurement sync item (user_id=%s local_id=%s err=%s)",
                    user_id,
                    local_id,
                    describe_error(exc),
                )

        # 8. Symptoms
        for item in payload.symptoms:
            local_id = item.get("local_id")
            rec_uuid = _valid_uuid(item.get("symptom_uuid") or item.get("record_uuid"))
            try:
                existing = _find_existing(
                    sym_by_uuid, sym_by_local, rec_uuid, local_id, "symptom_uuid"
                )
                if _is_deleted_item(item):
                    if existing and existing.deleted_at is None:
                        existing.deleted_at = _parse_datetime_utc(item.get("deleted_at")) or now_utc
                        existing.updated_at = now_utc
                    if local_id is not None:
                        deleted_ids["symptoms"].append(int(local_id))
                        synced_ids["symptoms"].append(int(local_id))
                    if rec_uuid:
                        synced_uuids["symptoms"].append(rec_uuid)
                    continue

                symptom_name = (item.get("symptom_name") or item.get("name") or "").strip()
                if not symptom_name:
                    continue

                recorded_date = _parse_date(item.get("recorded_date") or item.get("date"))
                recorded_time = _parse_time(item.get("recorded_time") or item.get("time"))
                d, t = _split_datetime(item.get("symptom_datetime"))
                recorded_date = d or recorded_date
                recorded_time = t or recorded_time

                raw_sev = item.get("severity")
                severity = max(1, min(5, int(raw_sev))) if raw_sev is not None else None
                client_updated = _parse_datetime_utc(item.get("updated_at"))

                if existing:
                    if _should_apply_update(existing.updated_at, client_updated):
                        existing.symptom_name = symptom_name
                        existing.severity = severity
                        existing.note = item.get("note")
                        existing.recorded_date = recorded_date
                        existing.recorded_time = recorded_time
                        existing.deleted_at = None
                        existing.updated_at = now_utc
                    effective_uuid = str(existing.symptom_uuid)
                else:
                    effective_uuid = rec_uuid or str(uuid_lib.uuid4())
                    sm = Symptom(
                        symptom_uuid=effective_uuid,
                        local_id=local_id,
                        user_id=user_id,
                        symptom_name=symptom_name,
                        severity=severity,
                        note=item.get("note"),
                        recorded_date=recorded_date,
                        recorded_time=recorded_time,
                        updated_at=now_utc,
                    )
                    db.add(sm)
                    sym_by_uuid[effective_uuid] = sm
                    if local_id is not None:
                        sym_by_local[int(local_id)] = sm

                if local_id is not None:
                    synced_ids["symptoms"].append(int(local_id))
                synced_uuids["symptoms"].append(effective_uuid)
            except Exception as exc:
                logger.warning(
                    "Skipped invalid symptom sync item (user_id=%s local_id=%s err=%s)",
                    user_id,
                    local_id,
                    describe_error(exc),
                )

        await db.commit()
        return synced_ids, synced_uuids, deleted_ids

    @staticmethod
    async def _build_response(
        db: AsyncSession,
        payload: SyncPayload,
        user_id: int,
        now_utc: datetime_cls,
        outcome: _SyncOutcome,
        rejected: Dict[str, List[Dict[str, Any]]],
    ) -> SyncResponse:
        # Build canonical delta/full server_data response
        since = _as_utc(payload.last_synced_at)

        # No row cap: the client moves its cursor to server_timestamp after this response,
        # so anything left out here would never be sent again.
        async def _pull(model_cls):
            stmt = select(model_cls).where(model_cls.user_id == user_id)
            if since is not None:
                stmt = stmt.where(model_cls.updated_at > since)
            else:
                stmt = stmt.where(model_cls.deleted_at.is_(None))
            stmt = stmt.order_by(model_cls.updated_at.desc())
            return (await db.execute(stmt)).scalars().all()

        server_bs = await _pull(BloodSugar)
        server_bp = await _pull(BloodPressure)
        server_fi = await _pull(FoodIntake)
        server_pa = await _pull(PhysicalActivity)
        server_mp = await _pull(MedicationPrescription)
        server_mi = await _pull(MedicationIntake)
        server_bm = await _pull(BodyMeasurement)
        server_sym = await _pull(Symptom)

        server_data: Dict[str, List[Dict[str, Any]]] = {
            "blood_sugar": [
                {
                    "id": b.id,
                    "record_uuid": str(b.record_uuid),
                    "local_id": b.local_id,
                    "blood_sugar_level": float(b.level),
                    "blood_measurement_unit": b.unit,
                    "blood_measurement_context": b.meal_relation,
                    "type_measurement": b.type_measurement,
                    "date_taken_on": str(b.date_taken_on) if b.date_taken_on else None,
                    "time_taken_on": b.time_taken_on.strftime("%H:%M:%S") if b.time_taken_on else None,
                    "note": b.note,
                    "updated_at": _as_utc(b.updated_at).isoformat() if b.updated_at else None,  # type: ignore[union-attr]
                    "deleted_at": _as_utc(b.deleted_at).isoformat() if b.deleted_at else None,  # type: ignore[union-attr]
                }
                for b in server_bs
            ],
            "blood_pressure": [
                {
                    "id": b.id,
                    "record_uuid": str(b.record_uuid),
                    "local_id": b.local_id,
                    "systolic": b.systolic,
                    "diastolic": b.diastolic,
                    "pulse": b.pulse,
                    "date_taken_on": str(b.date_taken_on) if b.date_taken_on else None,
                    "time_taken_on": b.time_taken_on.strftime("%H:%M:%S") if b.time_taken_on else None,
                    "note": b.note,
                    "updated_at": _as_utc(b.updated_at).isoformat() if b.updated_at else None,  # type: ignore[union-attr]
                    "deleted_at": _as_utc(b.deleted_at).isoformat() if b.deleted_at else None,  # type: ignore[union-attr]
                }
                for b in server_bp
            ],
            "food_intake": [
                {
                    "id": f.id,
                    "record_uuid": str(f.record_uuid),
                    "local_id": f.local_id,
                    "food_description": f.food_description,
                    "quantity": f.quantity,
                    "calories": f.calories,
                    "meal_type": f.meal_type,
                    "portion_size": f.portion_size,
                    "intake_date": str(f.intake_date) if f.intake_date else None,
                    "intake_time": f.intake_time.strftime("%H:%M:%S") if f.intake_time else None,
                    "note": f.note,
                    "updated_at": _as_utc(f.updated_at).isoformat() if f.updated_at else None,  # type: ignore[union-attr]
                    "deleted_at": _as_utc(f.deleted_at).isoformat() if f.deleted_at else None,  # type: ignore[union-attr]
                }
                for f in server_fi
            ],
            "physical_activity": [
                {
                    "id": p.id,
                    "record_uuid": str(p.record_uuid),
                    "local_id": p.local_id,
                    "exercise_type": p.exercise_type,
                    "intensity_level": p.intensity_level,
                    "duration_minutes": p.duration_minutes,
                    "exercise_time": p.exercise_time.strftime("%H:%M:%S") if p.exercise_time else None,
                    "calories_burned": p.calories_burned,
                    "exercise_date": str(p.exercise_date) if p.exercise_date else None,
                    "note": p.note,
                    "updated_at": _as_utc(p.updated_at).isoformat() if p.updated_at else None,  # type: ignore[union-attr]
                    "deleted_at": _as_utc(p.deleted_at).isoformat() if p.deleted_at else None,  # type: ignore[union-attr]
                }
                for p in server_pa
            ],
            "medication_prescriptions": [
                {
                    "id": m.id,
                    "prescription_uuid": str(m.prescription_uuid),
                    "local_id": m.local_id,
                    "medication_name": m.medication_name,
                    "medication_type": m.medication_type,
                    "dosage": m.dosage,
                    "frequency": m.frequency,
                    "active": m.active,
                    "note": m.note,
                    "updated_at": _as_utc(m.updated_at).isoformat() if m.updated_at else None,  # type: ignore[union-attr]
                    "deleted_at": _as_utc(m.deleted_at).isoformat() if m.deleted_at else None,  # type: ignore[union-attr]
                }
                for m in server_mp
            ],
            "medication_intake": [
                {
                    "id": m.id,
                    "intake_uuid": str(m.intake_uuid),
                    "local_id": m.local_id,
                    "medication_id": m.medication_id,
                    "local_medication_id": m.local_medication_id,
                    "dosage_taken": m.dosage_taken,
                    "session": m.session,
                    "intake_date": str(m.intake_date) if m.intake_date else None,
                    "intake_time": m.intake_time.strftime("%H:%M:%S") if m.intake_time else None,
                    "note": m.note,
                    "updated_at": _as_utc(m.updated_at).isoformat() if m.updated_at else None,  # type: ignore[union-attr]
                    "deleted_at": _as_utc(m.deleted_at).isoformat() if m.deleted_at else None,  # type: ignore[union-attr]
                }
                for m in server_mi
            ],
            "body_measurements": [
                {
                    "id": m.id,
                    "measurement_uuid": str(m.measurement_uuid),
                    "local_id": m.local_id,
                    "height_cm": float(m.height_cm),
                    "weight_kg": float(m.weight_kg),
                    "bmi": float(m.bmi),
                    "measurement_date": str(m.measurement_date) if m.measurement_date else None,
                    "measurement_time": m.measurement_time.strftime("%H:%M:%S") if m.measurement_time else None,
                    "note": m.note,
                    "updated_at": _as_utc(m.updated_at).isoformat() if m.updated_at else None,  # type: ignore[union-attr]
                    "deleted_at": _as_utc(m.deleted_at).isoformat() if m.deleted_at else None,  # type: ignore[union-attr]
                }
                for m in server_bm
            ],
            "symptoms": [
                {
                    "id": s.id,
                    "symptom_uuid": str(s.symptom_uuid),
                    "local_id": s.local_id,
                    "symptom_name": s.symptom_name,
                    "severity": s.severity,
                    "recorded_date": str(s.recorded_date) if s.recorded_date else None,
                    "recorded_time": s.recorded_time.strftime("%H:%M:%S") if s.recorded_time else None,
                    "note": s.note,
                    "updated_at": _as_utc(s.updated_at).isoformat() if s.updated_at else None,  # type: ignore[union-attr]
                    "deleted_at": _as_utc(s.deleted_at).isoformat() if s.deleted_at else None,  # type: ignore[union-attr]
                }
                for s in server_sym
            ],
        }

        return SyncResponse(
            success=True,
            server_timestamp=now_utc.isoformat(),
            synced_ids=outcome.synced_ids,
            synced_uuids=outcome.synced_uuids,
            deleted_ids=outcome.deleted_ids,
            rejected=rejected,
            server_data=server_data,
        )
