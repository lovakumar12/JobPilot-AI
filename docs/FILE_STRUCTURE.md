# JobPilot AI — Planned File Structure (Phase 0)

```text
JobPilot-AI/
├── .env.example                     # Complete environment variable template (no real secrets)
├── .gitignore
├── BUILD_STATUS.md                  # Concise phase progress tracker
├── TODO.md                          # Concise milestone checklist
├── README.md                        # Project overview & setup guide
├── Dockerfile                       # Production container (FastAPI + optional Playwright Chromium)
├── docker-compose.yml               # Local stack: Postgres + Backend + Frontend
├── render.yaml                      # Render backend + static frontend blueprint
├── docs/
│   ├── ARCHITECTURE.md              # System architecture, agents, DB schema, security/costs
│   ├── FILE_STRUCTURE.md            # Planned repository layout
│   ├── IMPLEMENTATION_PLAN.md       # Phased roadmap (Phases 0-8) & env variable catalog
│   └── DEPLOYMENT.md                # Render + Supabase + S3 + AWS alternative instructions
├── backend/
│   ├── requirements.txt
│   ├── pyproject.toml
│   ├── alembic.ini
│   ├── alembic/
│   │   ├── env.py
│   │   └── versions/
│   ├── app/
│   │   ├── main.py                  # FastAPI app entrypoint, CORS, rate-limit, routers
│   │   ├── core/
│   │   │   ├── config.py            # Pydantic settings & safety limits
│   │   │   ├── security.py          # Password hashing, JWT auth, encryption helpers
│   │   │   ├── database.py          # SQLAlchemy engine, session dependency
│   │   │   └── logging.py           # Structured audit-safe logging (redacts secrets)
│   │   ├── models/                  # SQLAlchemy ORM models (13 tables)
│   │   │   ├── __init__.py
│   │   │   ├── candidate.py         # candidate_profiles, resumes, candidate_skills
│   │   │   ├── jobs.py              # job_preferences, job_sources, job_listings, job_matches
│   │   │   ├── applications.py      # tailored_documents, applications, application_answers, application_logs
│   │   │   └── system.py            # api_usage, system_settings
│   │   ├── schemas/                 # Pydantic request/response DTOs
│   │   ├── api/
│   │   │   ├── deps.py              # Current user auth & DB session dependencies
│   │   │   └── v1/
│   │   │       ├── router.py
│   │   │       ├── health.py        # GET /health, /health/ready
│   │   │       ├── auth.py          # Login, current user, password update
│   │   │       ├── candidate.py     # Candidate Vault CRUD & resume upload/preview/signed URL
│   │   │       ├── search.py        # Start search run, live status, results, preferences
│   │   │       ├── matching.py      # Re-score, match breakdown, tailored docs
│   │   │       ├── applications.py  # Auto-apply trigger, queue, tracker, CSV/XLSX export
│   │   │       ├── settings.py      # Scoring weights, budgets, kill switches, API usage
│   │   │       └── security.py      # Audit logs, backup export metadata
│   │   ├── services/
│   │   │   ├── storage/             # StorageProvider interface + S3Storage + LocalStorage
│   │   │   ├── llm/                 # LLMProvider interface + GeminiFlashProvider + MockLLMProvider
│   │   │   ├── resume/              # PDF extractor, parser, factual resume customizer, cover letter
│   │   │   ├── discovery/           # JobSourceAdapter + JSearch, SerpApi, Adzuna, Greenhouse, Lever, Mock
│   │   │   ├── matching/            # Hard filters, deterministic scorer, skill gap analyzer
│   │   │   ├── apply/               # Eligibility checker, Greenhouse/Lever API submitters, Playwright filler
│   │   │   ├── tracking/            # Deduplication, status transitions, CSV/Excel exporter
│   │   │   └── cost/                # API usage metering, budget guard, cost estimator
│   │   └── agents/                  # LangGraph workflows
│   │       ├── state.py
│   │       ├── discovery_graph.py   # Agent A
│   │       ├── intelligence_graph.py# Agent B
│   │       └── application_graph.py # Agent C
│   └── tests/
│       ├── conftest.py
│       ├── unit/
│       └── integration/
└── frontend/
    ├── package.json
    ├── tsconfig.json
    ├── vite.config.ts               # React + Vite + PWA manifest & service worker
    ├── tailwind.config.js
    ├── index.html
    ├── public/
    │   └── icons/                   # Android PWA app icons (192x192, 512x512)
    └── src/
        ├── main.tsx
        ├── App.tsx
        ├── api/                     # Typed fetch client + React Query hooks
        ├── components/              # Layout, sidebar/bottom-nav, status badges, progress bar
        ├── pages/
        │   ├── LoginPage.tsx
        │   ├── DashboardPage.tsx          # 1. Dashboard metrics + quick launch
        │   ├── NewSearchPage.tsx          # 2. New Job Search + cost estimate + live progress
        │   ├── SearchResultsPage.tsx      # 3. Search Results + scores + filters
        │   ├── ResumeManagementPage.tsx   # 4. Candidate Vault + PDF upload/preview + verification
        │   ├── JobDetailsPage.tsx         # 5. Job Details + match breakdown + tailored docs + apply
        │   ├── ApplicationTrackerPage.tsx # 6. Tracker + Needs Your Action queue + CSV/XLSX export
        │   ├── ApplicationHistoryPage.tsx # 7. Application History & audit logs
        │   ├── ApiUsagePage.tsx           # 8. API & Cost Usage + budgets
        │   ├── SettingsPage.tsx           # 9. Weights, limits, auto-apply pause switch
        │   └── SecurityPage.tsx           # 10. Password, session, key status, audit events
        └── tests/
```
