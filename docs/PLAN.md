# AI Job Hunter — Implementation Plan

**Stack Choice:** Python 3.12+ Modular Monolith (`FastAPI` + `SQLAlchemy` + `Alembic` + `Telethon` + `aiogram` + `APScheduler`) + `PostgreSQL` + `Next.js` dashboard, packaged with `Docker Compose`.

**Status (2026-12-04):** Sprints 0–4 implemented. Backend: 10/10 tests pass. Frontend: typecheck + production build pass, 6 Playwright E2E tests pass. Full stack verified locally in Docker Compose, including the Caddy HTTPS reverse proxy. Production images hardened: `backend/.dockerignore` + `frontend/.dockerignore` keep `.env`, `*.session`, `.venv`, `node_modules`, CVs, and caches out of image layers; `sources.yaml` is mounted read-only into the worker so first-run seeding works in Docker. Remaining pre-launch work: supply `ANTHROPIC_API_KEY` (if AI explanations are wanted; app degrades gracefully without it), point `JBH_DOMAIN` at your domain, generate a fresh `SECRET_KEY` on the VPS (plus `POSTGRES_PASSWORD`, `APP_ENV=production`, `DEBUG=false`), run one-time interactive Telethon login (`python -m app.modules.job_collector.login_telegram`), schedule `infrastructure/backup-db.sh`, and verify the full stack on the VPS.

---

## Phase 0 — Environment & Foundation (Completed)
- Modular monolith directory layout (`backend/`, `frontend/`, `infrastructure/`, `docs/`).
- `.gitignore` configured to block `.env`, `*.session`, `cv_storage/`, and `.venv/`.
- `backend/.env.example` + local `backend/.env` and `sources.yaml` seed template.
- `infrastructure/docker-compose.yml` (`postgres`, `backend`, `worker`) + `backend/Dockerfile` (Python 3.12).
- FastAPI skeleton (`app/main.py`, `core/`, `database/`, `api/v1/`, `workers/`, and all 9 domain modules) + smoke tests.

---

## Sprint 1 (Days 1–4) — Database, Auth/RBAC & CV Parser
**Goal:** Working local backend with PostgreSQL schema, invite-only auth, role-based access, and CV upload/profile editing.

1. **PostgreSQL Schema & Migrations (14 Tables)**
   - Define SQLAlchemy models and initial Alembic migration:
     `users`, `invitations`, `cv_documents`, `cv_profiles`, `skills`, `job_sources`, `user_sources`, `jobs`, `job_skills`, `job_matches`, `saved_jobs`, `applications`, `notifications`, `audit_logs`.
   - Enforce `user_id` ownership on all personal tables.
2. **Authentication, Invites & RBAC**
   - Roles: `super_admin`, `admin`, `user`.
   - Endpoints: `POST /api/v1/auth/login`, `POST /api/v1/auth/accept-invite`, admin invite/user endpoints, superadmin admin/settings/audit endpoints.
   - Password hashing (`bcrypt`), JWT access tokens, TOTP 2FA (`pyotp`) + login rate limiting for admins, and `audit_logs` recording.
3. **CV Upload, Extraction & Editable Profile**
   - Store uploaded PDF/DOCX files privately in `CV_STORAGE_DIR` (never publicly served).
   - Extract text via `PyMuPDF` and `python-docx`.
   - Endpoints: `POST /api/v1/cv/upload`, `GET /api/v1/cv/profile`, `PUT /api/v1/cv/profile` (supporting multiple CV profiles per user).
4. **Tests**
   - Auth, invite acceptance, CV upload/extraction, and cross-user isolation tests (confirming user A cannot read user B's CV or profile).

---

## Sprint 2 (Days 5–9) — Job Sources, Collectors & Normalizer
**Goal:** Reliable vacancy ingestion from Telegram channels and websites with deduplication.

1. **Source Registry & Interface**
   - Unified collector interface: `fetch()` -> raw posts, `normalize()` -> standard job payload.
   - Load initial sources from `sources.yaml` on first run.
   - Admin endpoints (`/api/v1/sources`) and user source preferences/keyword filters (`/api/v1/me/sources`).
2. **Telethon Live Listener (`app/modules/job_collector`)**
   - Connect using user's Telegram API credentials with persistent session storage.
   - Listen live to joined channels/groups (Afriwork, GeezJobs, HaHuJobs, etc.) with `last_message_id` tracking and gentle rate limiting.
3. **Website Poller (APScheduler + `httpx` + `BeautifulSoup`)**
   - Periodic polling (every 2–5 minutes) for Ethiojobs and target company career pages.
4. **Job Normalization & Deduplication (`app/modules/job_parser`)**
   - Preserve original vacancy text alongside cleaned fields (`title`, `company`, `location`, `deadline`, `education`, `experience`, `skills`).
   - Deduplicate using `source_id` + normalized fingerprint of `(title, company, deadline)`.

---

## Sprint 3 (Days 10–14) — 3-Stage Matching Engine & Telegram Bot
**Goal:** Score vacancies accurately, generate AI explanations only when justified, and deliver actionable Telegram alerts.

1. **Stage 1: Eligibility Filter (Deterministic, No AI)**
   - Drop jobs failing location (Addis Ababa or remote), expired deadline, education fit, experience ceiling, or mandatory qualifications.
   - Rule: AI can never override a failed eligibility check.
2. **Stage 2: Weighted Scoring (Out of 100)**
   - Configurable weights per user (`Skills 40`, `Experience 20`, `Education 15`, `Location/Remote 15`, `Role/Title 10`).
   - Store structured score breakdown and reasons in `job_matches`.
3. **Stage 3: AI Explanation (Cost-Controlled)**
   - Trigger LLM call only when score >= user's threshold and within super-admin daily AI limit.
   - Generate concise match summary, matching skills, missing qualifications, and recommendation.
4. **Telegram Bot (`aiogram`) & User Actions**
   - Commands: `/start <code>` (link via `/api/v1/telegram/link-code`), `/addsource`, `/sources`, `/pause`, `/resume`, `/latest`, `/saved`, `/threshold`, `/status`.
   - Inline alert buttons: Save, Open Application Link, Ignore, Open in Dashboard (human-in-the-loop only; never auto-applies).
   - Endpoints: `/jobs`, `/jobs/{id}`, `/matches`, `/jobs/{id}/save`, `/applications`, `/settings`.

---

## Sprint 4 (Days 15–19) — Next.js Dashboard, E2E Testing & VPS Prep
**Goal:** Full web UI for users, admins, and super admin, plus end-to-end verification and production packaging.

1. **Next.js + TypeScript + Tailwind CSS + shadcn/ui (`frontend/`)**
   - User views: Overview, All jobs, AI matches, My CV, Saved jobs, Applications, Notifications, Settings, Analytics.
   - Admin views: Users & invites, Sources, System health.
   - Super admin views: Admins, Global settings & AI usage limits, Audit log.
2. **Testing & Hardening**
   - Pytest full API + RBAC + tenant-isolation suite.
   - Playwright browser tests for critical dashboard flows.
3. **Deployment Readiness**
   - Add `frontend` service + Caddy HTTPS reverse proxy config for VPS migration, persistent volumes, and scheduled PostgreSQL backup script.

---

## Post-MVP Roadmap
- **LinkedIn Alert Email Collector:** Forwarded alert emails via IMAP or Gmail API (no login scraping or session cookies).
- **Image/Flyer Vacancy OCR:** Tesseract OCR or vision model for Ethiopian job postings shared as images.
- **Extra Feeds:** ReliefWeb, Remotive, and We Work Remotely RSS/API collectors.

---

## Prerequisites Needed From You
1. **Your latest CV** (PDF or DOCX) for real-world parsing and skill-matching calibration.
2. **Telegram API credentials** (`TELEGRAM_API_ID`, `TELEGRAM_API_HASH` from `my.telegram.org`) and **Bot Token** (`@BotFather`) in `backend/.env`.
3. **LLM API key** (e.g., `ANTHROPIC_API_KEY`) for Stage 3 match explanations.
