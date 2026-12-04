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
4. Run browser (Playwright) tests:
   ```powershell
   cd frontend
   npm ci
   npm run test:e2e:install   # one-time: install Chromium
   npm run test:e2e           # starts Next.js automatically
   ```

## Docker Compose (Full Stack w/ Python 3.12 & PostgreSQL)

```powershell
docker compose -f infrastructure/docker-compose.yml up --build
```

The stack includes a Caddy HTTPS reverse proxy on ports 80/443. It routes `/api/*` and
`/health` to the backend and everything else to the frontend. Set your domain in
`infrastructure/.env` (gitignored) before deploying to a VPS:

```dotenv
JBH_DOMAIN=jobs.example.com
```

Without `JBH_DOMAIN`, Caddy serves `localhost` with an internal certificate for local testing.
The frontend uses the relative API base `/api/v1` by default; override
`NEXT_PUBLIC_API_BASE_URL` at build time only if you need to call the API directly.

Generate a fresh `SECRET_KEY` for production (never commit it):

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

## Security Rules

- Secrets (`.env`, Telegram `.session` files, CV files) are gitignored and never committed.
- Collect only from authorized sources; LinkedIn uses forwarded job-alert emails only (no login scraping).
- Every personal query filters by `user_id`.
- Deterministic eligibility & weighted scoring run before any LLM call.
