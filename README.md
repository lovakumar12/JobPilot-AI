# JobPilot AI

Personal AI job discovery, resume matching, and automated application platform (Desktop & installable Android PWA).

## Key Capabilities
- **One-Time Candidate Vault:** Store your verified resume PDF, years of experience, preferred locations, optional cover letter, and common application answers once.
- **Automated Job Discovery (Agent A):** Searches configured APIs (JSearch, SerpApi Google Jobs, Adzuna, Greenhouse, Lever), verifies `Asia/Kolkata` posting dates, filters, and deduplicates.
- **Deterministic-First Matching (Agent B):** Evaluates hard filters and weighted suitability scores (`30%` skills, `25%` experience, `20%` responsibilities, `15%` projects/domain, `10%` preferences) before making optional Gemini Flash LLM calls for shortlisted roles.
- **2-Tier Auto-Apply + Minimal Manual Handoff (Agent C):**
  - **Tier 1:** Direct submission via authorized ATS APIs (Greenhouse, Lever).
  - **Tier 2:** Playwright automated form-filling for permitted public ATS/company career forms.
  - **Tier 3:** Clean handoff to **Needs Your Action (`MANUAL_ACTION_REQUIRED`)** whenever a job hits a login wall, CAPTCHA, OTP, or unverified question—never bypassing protections or fabricating submissions.
- **Live Tracker & Cost Controls:** Real-time dashboard, CSV/Excel export, daily/monthly API budgets, and instant pause/kill switches.

## Quick Start (Phase 1 Foundation)

1. **Create `.env` from template:**
   ```bash
   cp .env.example .env
   ```
2. **Generate your Argon2 password hash and add it to `.env` (`ADMIN_PASSWORD_HASH`):**
   ```bash
   python backend/scripts/hash_password.py
   ```
3. **Start PostgreSQL + Backend + Frontend with Docker Compose:**
   ```bash
   docker compose up --build
   ```
   - Frontend: `http://localhost:5173`
   - Backend API & Swagger (dev): `http://localhost:8000/docs`
   - Health check: `http://localhost:8000/api/v1/health`

4. **Run Tests (inside Docker or local Python/Node):**
   ```bash
   docker compose run --rm backend pytest
   docker compose run --rm frontend npm test
   ```

## Project Documentation
- [Architecture & Database Schema](docs/ARCHITECTURE.md)
- [Planned File Structure](docs/FILE_STRUCTURE.md)
- [Implementation Plan & Environment Variables](docs/IMPLEMENTATION_PLAN.md)
- [Production Deployment & Security Guide](docs/DEPLOYMENT.md)
- [Build Status](BUILD_STATUS.md)
- [TODO](TODO.md)

## Current Status
**All 8 Phases (0–8)** are implemented and verified in Docker (`35` backend tests including headless Chromium Playwright + `2` frontend tests + `vite build` + PWA assets + live PostgreSQL 16 migrations). Cloud deployment via [render.yaml](render.yaml) and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) is ready for your Render/Supabase/S3 credentials.
