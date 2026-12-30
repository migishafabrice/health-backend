# DiaCare Health Backend (FastAPI, PostgreSQL, Clinical Scoring & Gemini AI)

High-performance Python FastAPI service providing PostgreSQL persistence (`diacaredb` schema), JWT authentication with refresh tokens, UUID-based offline-first mobile synchronization, unified ADA/WHO clinical scoring and analytics, advisory ML risk scoring, and Google Gemini AI coaching for Type 2 Diabetes self-management.

## Features
- **PostgreSQL Database Integration**: Implements the `diacaredb` schema across 9 tables (`profiles`, `blood_pressure`, `blood_sugar`, `food_intake`, `physical_activity`, `medication_prescriptions`, `medication_intake`, `body_measurements`, `symptoms`) with TLS verification enforced.
- **Authentication & Authorization**: JWT access + refresh tokens (`/api/v1/auth/{register,login,refresh,me}`), bcrypt password hashing, per-endpoint rate limiting, and strict per-user ownership checks across all CRUD, sync, analytics, ML, and AI endpoints.
- **UUID Offline-First Sync**: `POST /api/v1/sync` supports idempotent UUID-keyed upserts, soft-delete tombstones, 12h/24h time normalization, and incremental `last_synced_at` delta pulls.
- **Unified Clinical Analytics**: `GET /api/v1/analytics/summary` computes ADA/WHO U-shaped CDRI (`0.0–1.0`), Control Score (`0–100`), safety red-flag overrides, `mmol/L` conversion, HbA1c segregation, prescription-aware adherence, portion-balanced diet compliance, and WHO-scaled activity metrics.
- **Backend-Only Gemini AI Coaching**: `POST /api/v1/ai/recommendations` uses the `google-genai` async Interactions API (`store=False`, `gemini-4-hydrogen` / `gemini-3.5-flash-lite`) with deterministic clinical score locking and offline/fallback parity.
- **Interactive API Docs**: Swagger UI at `/docs` and ReDoc at `/redoc`.

## Setup & Running

1. **Environment Setup**:
   ```bash
   python -m venv venv
   venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Configuration**:
   Copy `.env.example` to `.env` and populate your PostgreSQL credentials, a strong random `SECRET_KEY` (>= 32 chars), and your `GEMINI_API_KEY`.

3. **Run Automated Tests**:
   ```bash
   pip install -r diacare_ml/requirements.txt  # plotting packages for ML training and its tests
   python -m pytest tests diacare_ml/tests -v
   ```

4. **Start Dev Server**:
   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

## Test Deployment

Build the image from this folder. It includes the `diacare_ml` package, which the API needs to start:

```bash
docker build -t diacare-backend .
docker run -p 8000:8000 --env-file .env diacare-backend
```

- The image defaults to `ENVIRONMENT=staging`: a failed database connection or a placeholder `SECRET_KEY` stops startup instead of being ignored.
- Use a separate test database, and a `SECRET_KEY` that is not used anywhere else.
- For an existing database, run `migrations/001_analytics_indexes_and_checks.sql` once.
- Behind a hosting proxy, set `FORWARDED_ALLOW_IPS` (see `.env.example`), or all users share one login rate limit.
- If the log says `AI coaching is OFF`, reinstall the packages in `requirements.txt`.
