# Diacare Health Backend (FastAPI, PostgreSQL & Gemini AI)

High-performance Python FastAPI service providing database persistence for PostgreSQL (`diacaredb` schema), offline-first mobile synchronization, user authentication, and Google Gemini AI health recommendations for Type 2 Diabetes self-management.

## Features
- **PostgreSQL Database Integration**: Implements the complete `diacaredb` schema (Profiles, Blood Pressure, Blood Sugar, Food Intake, Physical Activity, Medication Prescriptions, Medication Intake, Appointments, Body Measurements, Symptoms).
- **Offline-First Data Sync**: `/sync` endpoint accepts batch payloads and resolves local-to-cloud record IDs.
- **AI Recommendation Engine**: `/ai/recommendations` utilizes Google Gemini AI (`gemini-3.6-flash`) with automatic model fallbacks and structured JSON parsing.
- **Authentication**: JWT access tokens and password hashing (`bcrypt`).
- **Interactive Documentation**: Swagger UI available at `/docs` and ReDoc at `/redoc`.

## Prerequisites
- Python 3.10+
- PostgreSQL database (or NeonDB)

## Setup & Running

1. **Environment Setup**:
   Create a virtual environment and install dependencies:
   ```bash
   python -m venv venv
   # On Windows:
   venv\Scripts\activate
   # On Linux/macOS:
   source venv/bin/activate

   pip install -r requirements.txt
   ```

2. **Configuration**:
   Copy `.env.example` to `.env` and fill in your database credentials and Gemini API Key:
   ```env
   DB_HOST=localhost
   DB_PORT=5432
   DB_NAME=health_db
   DB_USERNAME=postgres
   DB_PASSWORD=postgres
   DB_SCHEMA=diacaredb

   SECRET_KEY=your_secret_jwt_key
   GEMINI_API_KEY=your_gemini_api_key
   GEMINI_MODEL=gemini-3.6-flash
   ```

3. **Database Initialization**:
   Apply the database schema:
   ```bash
   psql -U postgres -d health_db -f postgres_schema.sql
   ```

4. **Start Dev Server**:
   ```bash
   uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
   ```

5. **API Documentation**:
   Navigate to `http://localhost:8000/docs`.
