-- ==============================================================================
-- Idempotent Migration 001: Analytics Date Indexes & Physiological Integrity
-- Target Schema: diacaredb (safe to re-run on existing Neon/PostgreSQL databases)
-- ==============================================================================
SET client_min_messages = WARNING;
SET search_path TO diacaredb;

-- 1. Ensure portion_size exists on food_intake
ALTER TABLE diacaredb.food_intake
    ADD COLUMN IF NOT EXISTS portion_size VARCHAR(50);

-- 2. Composite (user_id, <date>) indexes to accelerate date-windowed analytics & reports
CREATE INDEX IF NOT EXISTS idx_bloodpressure_user_date
    ON diacaredb.bloodpressure(user_id, date_taken_on DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_bloodsugar_user_date
    ON diacaredb.bloodsugar(user_id, date_taken_on DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_food_intake_user_date
    ON diacaredb.food_intake(user_id, intake_date DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_physical_activity_user_date
    ON diacaredb.physical_activity(user_id, exercise_date DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_medication_prescriptions_user_active
    ON diacaredb.medication_prescriptions(user_id, active)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_medication_intake_user_date
    ON diacaredb.medication_intake(user_id, intake_date DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_body_measurements_user_date
    ON diacaredb.body_measurements(user_id, measurement_date DESC)
    WHERE deleted_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_symptoms_user_date
    ON diacaredb.symptoms(user_id, recorded_date DESC)
    WHERE deleted_at IS NULL;

-- 3. Physiological NOT VALID check constraints (enforced on all new writes without
--    failing on legacy dirty historical rows until cleaned up)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_bp_physiological'
    ) THEN
        ALTER TABLE diacaredb.bloodpressure
            ADD CONSTRAINT chk_bp_physiological
            CHECK (systolic BETWEEN 40 AND 320 AND diastolic BETWEEN 20 AND 220 AND diastolic < systolic)
            NOT VALID;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_bs_level_positive'
    ) THEN
        ALTER TABLE diacaredb.bloodsugar
            ADD CONSTRAINT chk_bs_level_positive
            CHECK (level > 0 AND level <= 1000)
            NOT VALID;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_activity_duration_positive'
    ) THEN
        ALTER TABLE diacaredb.physical_activity
            ADD CONSTRAINT chk_activity_duration_positive
            CHECK (duration_minutes > 0 AND duration_minutes <= 1440)
            NOT VALID;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_body_measurements_positive'
    ) THEN
        ALTER TABLE diacaredb.body_measurements
            ADD CONSTRAINT chk_body_measurements_positive
            CHECK (height_cm BETWEEN 40 AND 260 AND weight_kg BETWEEN 10 AND 400 AND bmi > 0)
            NOT VALID;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_symptoms_severity_range'
    ) THEN
        ALTER TABLE diacaredb.symptoms
            ADD CONSTRAINT chk_symptoms_severity_range
            CHECK (severity IS NULL OR (severity BETWEEN 1 AND 5))
            NOT VALID;
    END IF;
END;
$$;

RESET client_min_messages;
