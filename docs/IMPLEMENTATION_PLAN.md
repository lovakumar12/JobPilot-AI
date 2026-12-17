# JobPilot AI — Phased Implementation Plan & Environment Variables (Phase 0)

## 1. Phase-by-Phase Execution Plan

Each phase ends with automated tests, verification of existing features, documentation updates (`README.md`, `BUILD_STATUS.md`, `TODO.md`), and user approval before starting the next phase.

### Phase 0: Project Analysis & Planning (Current)
- Inspect existing repository and local toolchain.
- Finalize modular monolith architecture, 3-agent LangGraph design, 2-tier auto-apply + manual handoff flow, 13-table schema, file layout, and environment variable catalog.
- **No paid cloud resources created.**

### Phase 1: Project Foundation
- Backend skeleton: FastAPI, Pydantic Settings, SQLAlchemy 2.x, Alembic setup, initial DB connection & `/api/v1/health` endpoint.
- Auth & security baseline: Single-user login (Argon2/bcrypt + JWT), CORS, security headers, rate-limiting middleware.
- Frontend skeleton: React + Vite + TypeScript + Tailwind CSS + Lucide icons + TanStack React Query + responsive navigation shell + Login & Dashboard placeholder pages.
- Local containerization: `Dockerfile`, `docker-compose.yml` (PostgreSQL + Backend + Frontend), `.env.example`.
- **Gate:** Backend unit/integration tests for auth & health pass; frontend builds cleanly; local Docker/dev stack boots.

### Phase 2: Resume Intelligence & Candidate Vault
- `StorageProvider` abstraction (`LocalStorageProvider` for dev, `S3StorageProvider` with private signed URLs for prod).
- PDF upload validation (magic bytes, size limits), text extraction (`pypdf` / `pdfplumber`), and structured parsing into `candidate_profiles`, `resumes`, `candidate_skills`.
- `LLMProvider` abstraction (`GeminiFlashProvider` + `MockLLMProvider`) for optional structured extraction fallback.
- Candidate Vault UI: PDF upload/preview, edit & verify extracted profile, store years of experience, optional default cover letter, and one-time common declarations (notice period, expected salary, work authorization, relocation).
- **Gate:** Upload, parse, verify, and signed-preview tests pass.

### Phase 3: Job Discovery Engine (Agent A)
- `JobSourceAdapter` interface + adapters for `JSearch`, `SerpApi Google Jobs`, `Adzuna` (optional), `Greenhouse`, `Lever`, and realistic `MockJobAdapter` (clearly tagged `is_mock=True`).
- Multi-title variation generator, pagination, `Asia/Kolkata` posting-date parser & freshness verifier (`Today`, `Yesterday`, `Last 3 Days`, `Custom`, `DATE_UNVERIFIED`).
- Cross-source deduplication (external ID, canonical URL, company+title normalization) + search result caching.
- LangGraph `discovery_graph` + New Job Search UI with pre-run API cost estimate and live progress indicator.
- **Gate:** Adapter unit tests (mocked HTTP), timezone/freshness edge-case tests, deduplication tests pass.

### Phase 4: Matching Engine (Agent B)
- Deterministic Python hard filters (experience range, location/remote, employment type, non-expired).
- Configurable weighted scoring (`30%` skills, `25%` experience, `20%` responsibilities, `15%` projects/domain, `10%` preferences) + categories (`85-100`, `70-84`, `55-69`, `<55`).
- Skill-gap extraction and concise match explanations (deterministic first; LLM summary only for top shortlisted jobs up to cap).
- Search Results & Job Details UI with score breakdown and filter/sort controls.
- **Gate:** Deterministic scoring calibration tests and LLM cap enforcement tests pass.

### Phase 5: Application Intelligence
- Job-specific cover letter generator and factual resume customizer (strictly preserves verified Candidate Vault facts; PDF/HTML output stored via `StorageProvider`).
- Application form-field mapper + reusable `application_answers` Q&A mapper (never guesses salary, notice period, work authorization, or relocation).
- Application eligibility checker (duplicate guard, verified declarations, kill switch, daily limit).
- **Gate:** No-fabrication verification tests, eligibility guard tests, and document generation tests pass.

### Phase 6: Authorized Auto-Apply & Playwright Form-Filler (Agent C)
- **Tier 1:** Greenhouse & Lever authorized ATS submission clients + confirmation capture.
- **Tier 2:** Permitted Playwright public web form-filler (opens public ATS/company forms without login walls, maps & fills fields from Candidate Vault, uploads resume/cover letter, submits).
- **Tier 3:** Clean abort-and-handoff to `MANUAL_ACTION_REQUIRED` on CAPTCHA, OTP, login wall, anti-bot gate, or unknown mandatory fields (with prepared docs + answers + original URL).
- Live progress view & "Needs Your Action" queue in frontend; instant auto-apply pause switch.
- **Gate:** ATS mock integration tests, Playwright form-filler tests against sample HTML forms, and CAPTCHA/login abort tests pass.

### Phase 7: Application Tracking, History & Cost Monitoring
- Full status lifecycle (`DISCOVERED` -> `CONFIRMED` / `FAILED` / `MANUAL_ACTION_REQUIRED` / `REJECTED` / `WITHDRAWN`).
- Tracker filters, search, sorting, and CSV/Excel (`.xlsx`) export.
- API & Cost Usage page (`api_usage` metering, daily/monthly budget alerts, emergency cost kill switch) + Application History & Security audit views.
- **Gate:** Export format tests, duplicate-apply prevention tests, and budget-block tests pass.

### Phase 8: Responsive PWA & Production Deployment
- Mobile-first responsive polish + Android installable PWA (`manifest.webmanifest`, icons, service worker, offline shell).
- Production `render.yaml`, `docs/DEPLOYMENT.md` (Render + Supabase PostgreSQL + Private AWS S3 + optional AWS alternative), HTTPS & security hardening, backup export utility.
- Live deployment smoke test & final acceptance verification across all 20 criteria.

---

## 2. Environment Variables Catalog (`.env.example`)

All secrets remain in environment variables locally and hosting secret stores in production—never committed to Git or exposed to `VITE_*` frontend variables.

### Core & Auth (Backend)
| Variable | Purpose | Example / Default |
|---|---|---|
| `APP_ENV` | Runtime environment (`development` / `production`) | `development` |
| `APP_SECRET_KEY` | JWT signing secret (min 32 random chars) | `change-me-in-env` |
| `FIELD_ENCRYPTION_KEY` | Fernet key for sensitive stored fields | `change-me-fernet-key` |
| `ADMIN_EMAIL` | Single-user login email | `candidate@example.com` |
| `ADMIN_PASSWORD_HASH` | Argon2/bcrypt hash of login password | *(generated via setup script)* |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | JWT lifetime in minutes | `720` |
| `CORS_ORIGINS` | Allowed frontend origins (comma-separated) | `http://localhost:5173` |

### Database
| Variable | Purpose | Example / Default |
|---|---|---|
| `DATABASE_URL` | PostgreSQL SQLAlchemy connection URI | `postgresql+psycopg://postgres:postgres@db:5432/jobpilot` |

### Document Storage
| Variable | Purpose | Example / Default |
|---|---|---|
| `STORAGE_BACKEND` | `local` (dev) or `s3` (production) | `local` |
| `LOCAL_STORAGE_PATH` | Local dev directory for uploaded/tailored PDFs | `./storage` |
| `AWS_REGION` | S3 bucket region | `ap-south-1` |
| `AWS_S3_BUCKET` | Private S3 bucket name | `jobpilot-private-docs` |
| `AWS_ACCESS_KEY_ID` | Least-privilege IAM key (omit if using IAM role) | *(secret)* |
| `AWS_SECRET_ACCESS_KEY` | Least-privilege IAM secret (omit if using IAM role) | *(secret)* |
| `S3_SIGNED_URL_EXPIRE_SECONDS` | Presigned URL TTL | `300` |

### AI / LLM Provider
| Variable | Purpose | Example / Default |
|---|---|---|
| `LLM_PROVIDER` | `gemini` or `mock` | `mock` |
| `GEMINI_API_KEY` | Google Gemini Flash API key | *(optional secret)* |
| `GEMINI_MODEL` | Model identifier | `gemini-2.0-flash` |

### Job Discovery APIs
| Variable | Purpose | Example / Default |
|---|---|---|
| `ENABLE_MOCK_JOB_SOURCE` | Allow realistic mock jobs in dev | `true` |
| `JSEARCH_API_KEY` | RapidAPI JSearch key | *(optional secret)* |
| `SERPAPI_API_KEY` | SerpApi Google Jobs key | *(optional secret)* |
| `ADZUNA_APP_ID` | Adzuna App ID (optional secondary) | *(optional)* |
| `ADZUNA_API_KEY` | Adzuna API key (optional secondary) | *(optional secret)* |
| `ADZUNA_COUNTRY` | Adzuna country code | `in` |

### Auto-Apply & Playwright Worker
| Variable | Purpose | Example / Default |
|---|---|---|
| `AUTO_APPLY_ENABLED` | Global auto-apply master switch | `false` |
| `PLAYWRIGHT_AUTOFILL_ENABLED` | Enable Tier-2 public form filler | `true` |
| `PLAYWRIGHT_HEADLESS` | Run Chromium headless (`true` in server/Docker) | `true` |
| `GREENHOUSE_API_KEY` | Optional Greenhouse partner/board credentials | *(optional secret)* |
| `LEVER_API_KEY` | Optional Lever posting/apply credentials | *(optional secret)* |

### Safety Limits & Cost Controls
| Variable | Purpose | Example / Default |
|---|---|---|
| `MAX_RESULTS_PER_SEARCH` | Hard cap on fetched jobs per search | `100` |
| `MAX_AI_EVALS_PER_SEARCH` | Cap on LLM evaluations per search | `20` |
| `MAX_TAILORED_RESUMES_PER_SEARCH` | Cap on tailored resume generations | `10` |
| `DAILY_APPLICATION_LIMIT` | Max automatic submissions per day | `10` |
| `MONTHLY_API_BUDGET_USD` | Monthly API spend cutoff | `10.00` |
| `DAILY_API_BUDGET_USD` | Daily API spend cutoff | `1.50` |

### Frontend (`frontend/.env`)
| Variable | Purpose | Example / Default |
|---|---|---|
| `VITE_API_BASE_URL` | Backend REST API base URL (no secrets!) | `http://localhost:8000/api/v1` |
