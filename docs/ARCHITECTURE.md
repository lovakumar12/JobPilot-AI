# JobPilot AI — Architecture (Phase 0)

## 1. Product Goal & Design Philosophy

JobPilot AI is a **single-user personal AI job search, matching, and automated application platform** (desktop + installable Android PWA).

Core user workflow:
1. **One-Time Candidate Vault:** Upload your resume PDF once, confirm extracted details, set years of experience, preferred locations, optional cover letter/template, and one-time answers for common application fields (notice period, expected salary, work authorization, relocation willingness, portfolio links).
2. **One-Click Daily Search & Auto-Apply Run:** Enter target job titles (e.g., `AI Engineer`, `ML Engineer`, `GenAI Engineer`) and target job count (`50` or `100`).
3. **Automated Pipeline:** The backend discovers fresh jobs, filters & scores suitability deterministically first (LLM only for shortlisted roles), prepares tailored documents, and automatically submits applications where permitted.
4. **Live Frontend & Minimal Manual Interruption:** The UI tracks live progress (`Discovered -> Matched -> Applying -> Submitted / Confirmed`). Any job that hits a login wall, CAPTCHA, OTP, or unverified required question stops cleanly without bypassing protections and moves to **Needs Your Action (`MANUAL_ACTION_REQUIRED`)** with pre-filled answers and tailored documents ready.

---

## 2. High-Level System Architecture

```mermaid
flowchart LR
    UI["React + Vite + TypeScript PWA"] -->|HTTPS + JWT| API["FastAPI Modular Monolith"]
    API --> LG["LangGraph Orchestrator"]
    LG --> A["Agent A: Job Discovery"]
    LG --> B["Agent B: Resume Intelligence"]
    LG --> C["Agent C: Application Engine"]
    A --> APIs["JSearch / SerpApi / Adzuna / Greenhouse / Lever"]
    B --> PY["Deterministic Python Scorer"]
    B --> LLM["LLM Provider Abstraction (Gemini Flash default)"]
    C --> T1["Tier 1: ATS APIs (Greenhouse, Lever)"]
    C --> T2["Tier 2: Playwright Public Form Filler"]
    C --> T3["Tier 3: Manual Action Queue"]
    API --> DB[("PostgreSQL (Supabase / Local)")]
    API --> S3[("AWS S3 Private Bucket / Local Dev Storage")]
```

### Technology Choices
- **Frontend:** React, Vite, TypeScript, Tailwind CSS, Lucide icons, TanStack React Query, Vite PWA plugin (installable on Android, mobile-first layout).
- **Backend:** Python, FastAPI, Pydantic v2, SQLAlchemy 2.x, Alembic, LangGraph.
- **Database:** PostgreSQL (Supabase free tier in cloud, containerized PostgreSQL locally).
- **Storage:** Private AWS S3 bucket with signed URLs in production; local filesystem adapter in development.
- **AI Provider Abstraction:** `LLMProvider` interface with **Gemini Flash** as the default optional provider. Deterministic Python parsing/matching runs first to minimize LLM token usage.
- **Automation Worker:** Async background task runner inside the modular monolith; Playwright runs headless Chromium for permitted public ATS/company forms (requires >=1 GB RAM worker or local Docker runner).

---

## 3. Agent Workflows (LangGraph)

### Agent A: Job Discovery Agent
1. Accepts search profile (job titles, experience range, preferred cities/remote, date window, employment type, target count `50`/`100`, min salary).
2. Generates title search variations (e.g., `AI Engineer`, `GenAI Engineer`, `LLM Engineer`, `Python AI Engineer`).
3. Queries enabled adapters (`JobSourceAdapter` interface):
   - **Aggregators:** JSearch API, SerpApi Google Jobs API, Adzuna API (optional secondary).
   - **Direct ATS Boards:** Greenhouse Job Board API, Lever Postings API.
   - **Platform Attribution:** Tags listings originating from LinkedIn, Naukri, Indeed, Glassdoor, Foundit, Shine, Apna, Instahyre, or Company Career Pages with actual source and original URL.
4. Normalizes fields, converts timestamps to `Asia/Kolkata`, enforces strict freshness rules (`Today`, `Yesterday`, `Last 3 Days`, `Custom`; labels missing dates `DATE_UNVERIFIED`).
5. Deduplicates by external source ID, canonical URL, and normalized `(company, title, location)` before persistence or AI calls.

### Agent B: Resume Intelligence Agent
1. Parses uploaded PDF resumes, extracts text and structured sections (skills, experience, education, projects), and lets the user verify/edit the **Candidate Vault** once.
2. Evaluates each fresh job in two stages:
   - **Hard Filters (Deterministic Python):** Mandatory experience bounds, location/remote match, employment type, non-expired status.
   - **Weighted Score (Deterministic Python first, optional LLM explanation for shortlisted jobs):**
     - Technical skill match: **30%**
     - Relevant experience: **25%**
     - Job responsibilities: **20%**
     - Projects & domain experience: **15%**
     - Location & preferences: **10%**
   - Categories: `85-100 Excellent`, `70-84 Good`, `55-69 Possible`, `<55 Excluded by default`.
3. Generates tailored cover letters and customized resume variants **only** for shortlisted high-match jobs (capped by configurable per-search limits), strictly preserving verified facts without fabrication.

### Agent C: Application Agent (2-Tier Auto-Apply + Manual Handoff)
1. Checks **Application Eligibility Gate** before any submission:
   - Global auto-apply is enabled (kill switch off) and daily application limit not reached.
   - Not a duplicate application (checked against `applications` by source ID, canonical URL, and company/role similarity).
   - Required candidate profile fields and declarations are verified (never guessed).
2. Selects execution tier:
   - **Tier 1 — Authorized ATS APIs:** Greenhouse & Lever direct submission integrations. Captures API confirmation ID and timestamp.
   - **Tier 2 — Permitted Public Web Form Filler (Playwright):** Opens public company/ATS application forms (no login wall), maps form inputs to Candidate Vault + tailored documents, fills fields, uploads resume PDF, and submits. Immediately aborts and hands off if it encounters CAPTCHA, OTP, login gate, anti-bot challenge, or unmapped mandatory declarations.
   - **Tier 3 — `MANUAL_ACTION_REQUIRED`:** For LinkedIn Easy Apply, Naukri, Indeed, Workday login/OTP portals, or blocked forms. Stores prepared resume, tailored cover letter, field-by-field answers, exact missing step reason, and direct apply URL.
3. Logs every state transition and API/submission attempt to `application_logs`. Never marks a job `SUBMITTED` or `CONFIRMED` without a verified response.

---

## 4. Database Schema (PostgreSQL + Alembic)

All tables use **UUID primary keys**, `created_at` / `updated_at` timestamps, foreign-key constraints, and query indexes:

1. `candidate_profiles` — Verified single-user personal details, years of experience, contact info, work authorization, notice period, salary expectations, relocation preference, default links.
2. `resumes` — Uploaded resume versions, S3/local storage key, extracted text, parsed JSON, verification status, active flag.
3. `candidate_skills` — Normalized skill entries with proficiency/years linked to `candidate_profiles`.
4. `job_preferences` — Saved search presets (titles, experience min/max, locations, date filter, employment type, min salary, target count).
5. `job_sources` — Configured discovery/ATS source adapters, enabled flags, rate limits, attribution metadata.
6. `job_listings` — Normalized discovered jobs (`external_job_id`, `canonical_url`, `company_name`, `title`, `location`, `experience_req`, `description`, `salary_text`, `posted_at_ist`, `updated_at_ist`, `discovered_at`, `source_name`, `application_method`, `date_verification_status`, `is_expired`).
7. `job_matches` — Per-job hard-filter outcome, weighted sub-scores, total score, category (`Excellent`/`Good`/`Possible`/`Excluded`), skill gaps, match explanation.
8. `tailored_documents` — Job-specific customized resumes (PDF/HTML/JSON) and cover letters linked to `job_listings` and `resumes`.
9. `applications` — End-to-end tracker (`DISCOVERED`, `DATE_VERIFIED`, `MATCHED`, `PREPARED`, `READY_TO_SUBMIT`, `SUBMITTED`, `CONFIRMED`, `FAILED`, `MANUAL_ACTION_REQUIRED`, `REJECTED`, `WITHDRAWN`), `confirmation_ref`, `blocker_reason`, `submitted_at`.
10. `application_answers` — Mapped question/answer pairs and reusable Q&A templates.
11. `application_logs` — Immutable audit trail of agent actions, form-fill steps, errors, and submission responses.
12. `api_usage` — Per-provider token/request counts and estimated USD cost for budget enforcement.
13. `system_settings` — Runtime limits (max results/search, max LLM evals, max tailored resumes, daily apply limit, auto-apply pause switch, emergency cost kill switch, scoring weights).

---

## 5. Security & Cost Controls

### Security
- Single-user authentication with Argon2/bcrypt password hashing and short-lived JWT tokens.
- Sensitive candidate fields encrypted at rest where appropriate; secrets strictly via environment variables (never in frontend or Git).
- Strict file-upload validation (PDF magic-byte check, size limits, sanitized filenames).
- Private AWS S3 bucket access via time-limited signed URLs.
- Rate limiting on auth and search/apply endpoints; external job descriptions treated as untrusted text (HTML sanitized, prompt-injection isolated).

### Cost Controls
- Search result caching + deduplication before any LLM call.
- Deterministic Python filters and scoring first; LLM only for top shortlisted jobs.
- Default safety caps: `100` results/search, `20` AI-intensive evaluations/search, `10` tailored resumes/search, `10` auto-applications/day, configurable daily & monthly API spending caps + emergency kill switch.
- Pre-search estimated API cost display in UI before executing large runs.
