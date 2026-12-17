# JobPilot AI

Personal AI job discovery, resume matching, and automated application platform (Desktop & installable Android PWA).

---

## Core Capabilities

- **One-Time Candidate Vault:** Upload your resume PDF once, verify extracted skills, years of experience, work authorization, notice period, cover letter template, and common Q&A declarations. Never fabricates credentials.
- **Automated Job Discovery (LangGraph Agent A):** Searches configured sources across title variations, converts publication dates to `Asia/Kolkata` (`DATE_VERIFIED` vs `DATE_UNVERIFIED`), enforces location/experience/employment filters, and deduplicates across sources.
  - **Free Keyless Feeds (No API key needed):** `RemoteOK`, `Jobicy`, `Himalayas`, `Remotive`, `Arbeitnow`, plus public `Greenhouse`, `Lever`, and `Ashby` company boards.
  - **Free Search APIs (No credit card):** `Serper.dev` (2,500 free Google queries targeting Greenhouse, Lever, Ashby, LinkedIn, Naukri, Indeed) and `SerpApi` (100/month free tier).
  - **Optional Secondary Aggregators:** `JSearch` and `Adzuna`.
- **Deterministic-First Matching (LangGraph Agent B):** Evaluates hard filters separately from configurable weighted compatibility (`30%` skills, `25%` experience, `20%` responsibilities, `15%` projects/domain, `10%` location/preferences) before optional LLM enrichment (`Groq`, `AWS Bedrock`, or `Gemini Flash`).
- **2-Tier Auto-Apply + Clean Manual Handoff (LangGraph Agent C):**
  - **Tier 1:** Authorized ATS APIs (`Greenhouse`, `Lever`).
  - **Tier 2:** Headless Chromium Playwright form-filling on permitted public ATS/company forms (`job-boards.greenhouse.io`, `jobs.lever.co`, `jobs.ashbyhq.com`, etc.).
  - **Tier 3 (`MANUAL_ACTION_REQUIRED`):** Detects CAPTCHA, login/OTP walls, missing declarations, or manual-only portals (`LinkedIn`, `Naukri`, `Indeed`) without ever bypassing protections or fabricating submissions.
- **Live Tracker, Exports & Cloud Backups:** Dashboard metrics, CSV/Excel export, daily/monthly API spend caps, instant kill switches, and **MongoDB Atlas** snapshot sync/restore.

---

## Quick Start (Local Docker Compose)

> **Prerequisites:** Docker Desktop (includes PostgreSQL 16, Python 3.12 + Playwright Chromium backend, and Node 22 React/Vite frontend).

1. **Create `.env` from template** (never commit `.env` to Git):
   ```powershell
   # Windows PowerShell
   Copy-Item .env.example .env
   ```
   ```bash
   # macOS / Linux
   cp .env.example .env
   ```

2. **Generate your Argon2id login password hash** (minimum 8 characters):
   ```bash
   docker compose run --rm --no-deps backend python scripts/hash_password.py
   ```
   Paste the printed hash into `.env` wrapped in **single quotes** so Docker Compose does not strip `$` characters:
   ```env
   ADMIN_EMAIL=you@example.com
   ADMIN_PASSWORD_HASH='$argon2id$v=19$m=65536,t=3,p=4$...'
   APP_SECRET_KEY=replace-with-your-own-32-plus-character-random-secret
   ```

3. **Add your free AI & job search keys in `.env`:**
   - **LLM:** `LLM_PROVIDER=groq` and `GROQ_API_KEY=...` (or `bedrock` / `gemini` / `mock`).
   - **Job Search:** `SERPER_API_KEY=...` (recommended free key from serper.dev); `RemoteOK`, `Jobicy`, `Himalayas`, `Remotive`, and `Arbeitnow` are already enabled with `$0` keyless config.
   - **Optional Cloud Backup:** `MONGODB_URI=mongodb+srv://...` and `MONGODB_DB_NAME=jobpilot_ai`.

4. **Start the full stack:**
   ```bash
   docker compose up -d --build
   ```
   - **Web App (PWA):** `http://localhost:5173/`
   - **Backend Health Ready:** `http://localhost:8000/api/v1/health/ready`
   - **Swagger API Docs (dev):** `http://localhost:8000/docs`

*(If you edit `.env` later, recreate the backend container so it reloads env vars: `docker compose up -d backend`.)*

---

## Daily Workflow in the App

1. **Resume Management (One-Time Setup):** Sign in, upload your PDF resume, review your name, email, phone, location, years of experience, **Work Authorization**, **Notice Period**, and **Skills**, then click **Save & Verify Vault**.
2. **New Job Search:** Select target roles, experience range, preferred locations (`Hyderabad`, `Bengaluru`, `Mumbai`, `Chennai`, `Pune`, `India`, `Remote`), and freshness window (`Today` enforces exact `Asia/Kolkata` calendar date; `Last 3 Days` or `Custom (7 Days)` provides broader coverage). Uncheck mock dev jobs for real listings only.
3. **1-Click Match & Auto-Apply:**
   - Click **Auto-Apply Eligible Jobs** on **Search Results**, or **Run Auto-Apply Batch** on **Application Tracker**.
   - JobPilot AI automatically scores unscored jobs, prepares tailored resume/cover-letter packets (prioritizing `ats_api` and `public_form` routes), submits eligible forms, and routes manual/CAPTCHA roles to **Needs Your Action**.
4. **Security & Backups:** Export `jobpilot_backup.json` or click **Sync to MongoDB** / **Restore MongoDB** when `MONGODB_URI` is configured.

---

## Environment Variables Reference

| Variable | Purpose | Required / Default |
|---|---|---|
| `APP_SECRET_KEY` | JWT & signed URL HMAC secret (32+ chars) | Required in production |
| `ADMIN_EMAIL` / `ADMIN_PASSWORD_HASH` | Single-owner login email & Argon2id hash | Required |
| `DATABASE_URL` | PostgreSQL URI (`postgres://` auto-normalized; falls back to SQLite `/tmp/jobpilot.db` on Render if unset) | Required for persistent Postgres |
| `MONGODB_URI` / `MONGODB_DB_NAME` | MongoDB Atlas URI for Vault/resume cloud backup & auto-restore | Optional (`jobpilot_ai`) |
| `STORAGE_BACKEND` / `AWS_S3_BUCKET` | `local` in dev; `s3` + `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` for private S3 PDFs | `local` |
| `LLM_PROVIDER` / `GROQ_API_KEY` | `groq`, `bedrock`, `gemini`, or `mock` | `groq` / `mock` |
| `SERPER_API_KEY` / `SERPAPI_API_KEY` | Google Search ATS + portal discovery | Recommended (`SERPER_API_KEY`) |
| `ENABLE_REMOTEOK_SOURCE`, `ENABLE_JOBICY_SOURCE`, `ENABLE_HIMALAYAS_SOURCE`, `ENABLE_REMOTIVE_SOURCE`, `ENABLE_ARBEITNOW_SOURCE` | Zero-key public job feeds | `true` (`ENABLE_THEMUSE_SOURCE=false`) |
| `AUTO_APPLY_ENABLED`, `PLAYWRIGHT_AUTOFILL_ENABLED`, `DAILY_APPLICATION_LIMIT` | Safety kill-switch, Chromium form filler, daily submission cap | `false`, `true`, `10` |
| `VITE_API_BASE_URL` | Public backend API base URL for frontend | `http://localhost:8000/api/v1` |

See [.env.example](.env.example) for the complete list of safety budgets and ATS board slug variables.

---

## Free Cloud Deployment (Render + Android PWA)

1. Open **https://dashboard.render.com/blueprint** and connect your GitHub repo (`render.yaml` is at the repository root).
2. Render creates:
   - `jobpilot-db` — Free PostgreSQL database (auto-wired to `DATABASE_URL`)
   - `jobpilot-ai-api` — Docker FastAPI backend (`alembic upgrade head` + `uvicorn` bound to `${PORT:-8000}`)
   - `jobpilot-ai-web` — Static React PWA site (`frontend/dist`)
3. Set the `sync: false` secrets in Render Dashboard:
   - On `jobpilot-ai-api`: `APP_SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD_HASH` (paste `$argon2id$...` **without** outer quotes in Render's UI), `CORS_ORIGINS` (`https://<your-frontend>.onrender.com`), `GROQ_API_KEY`, `SERPER_API_KEY`, and optional `MONGODB_URI` / `AWS_S3_*`.
   - On `jobpilot-ai-web`: `VITE_API_BASE_URL` (`https://<your-api>.onrender.com/api/v1`).
4. **Render Free Tier Note:** [render.yaml](render.yaml) sets `PLAYWRIGHT_AUTOFILL_ENABLED=false` because Render's 512 MB free instance lacks RAM for headless Chromium; ATS APIs, scoring, packet preparation, and manual tracking run cleanly in <200 MB, while full Playwright form-filling runs in local Docker or `>=2 GB RAM` instances.
5. **Install on Android (PWA):** Open your HTTPS frontend URL in Chrome on Android → menu (**⋮**) → **Install app**.

---

## Running Tests

```bash
# Backend (39 unit + integration tests, including Playwright form tests)
docker compose exec -T backend pytest

# Frontend (Vitest + TypeScript check + production Vite build)
docker compose exec -T frontend sh -c "npm test && npm run build"
```

---

## Additional Documentation

- [Architecture & Database Schema](docs/ARCHITECTURE.md)
- [File Structure](docs/FILE_STRUCTURE.md)
- [Implementation Plan & Environment Guide](docs/IMPLEMENTATION_PLAN.md)
- [Production Deployment & Security Checklist](docs/DEPLOYMENT.md)
- [Build Status](BUILD_STATUS.md) · [TODO](TODO.md)
