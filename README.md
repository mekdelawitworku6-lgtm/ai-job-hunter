# AI Job Hunter

Private platform that collects vacancies from Telegram channels, websites, and LinkedIn alert emails, scores them against each user's CV with deterministic rules + AI explanations, and delivers real-time alerts via Telegram.

## Architecture (Modular Monolith)

- **Backend & Workers (`backend/`)**: Python 3.12 + FastAPI, SQLAlchemy + Alembic, Telethon (live channel listener), aiogram (alert & command bot), APScheduler (website & email pollers), and PyMuPDF/python-docx (CV parsing).
- **Database**: PostgreSQL 16 (14 core tables with strict per-user data isolation).
- **Frontend (`frontend/`)**: Next.js + TypeScript + Tailwind CSS + shadcn/ui (initialized in Sprint 4).
- **Infrastructure (`infrastructure/`)**: Docker Compose (`postgres`, `backend`, `worker`, `frontend`).

## Quick Start (Local Python Environment)

1. Copy environment variables:
   ```powershell
   Copy-Item backend\.env.example backend\.env
   ```
2. Activate the Python virtual environment and run the API:
   ```powershell
   cd backend
   .\.venv\Scripts\Activate.ps1
   uvicorn app.main:app --reload
   ```
3. Run tests:
   ```powershell
   cd backend
   .\.venv\Scripts\pytest
   ```

## Docker Compose (Full Stack w/ Python 3.12 & PostgreSQL)

```powershell
docker compose -f infrastructure/docker-compose.yml up --build
```

## Security Rules

- Secrets (`.env`, Telegram `.session` files, CV files) are gitignored and never committed.
- Collect only from authorized sources; LinkedIn uses forwarded job-alert emails only (no login scraping).
- Every personal query filters by `user_id`.
- Deterministic eligibility & weighted scoring run before any LLM call.
