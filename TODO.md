# JobPilot AI — TODO

## Phases 0–8 (Implemented & Locally Verified in Docker)
- [x] Phase 0: Architecture, planned file structure, implementation plan, env catalog
- [x] Phase 1: FastAPI, PostgreSQL/Alembic, Argon2/JWT auth, React/Vite/Tailwind shell, Docker
- [x] Phase 2: Candidate Vault, PDF upload/parsing, local + S3 storage with signed URLs
- [x] Phase 3: Job Discovery Agent + adapters + `Asia/Kolkata` freshness + dedup + Search UI
- [x] Phase 4: Weighted Matching Engine + Hard Filters + Match Breakdown UI
- [x] Phase 5: Tailored cover letter/resume generator + field mapper + eligibility gate
- [x] Phase 6: Greenhouse/Lever APIs + Playwright Chromium public form-filler + `MANUAL_ACTION_REQUIRED` queue
- [x] Phase 7: CSV/XLSX export, status lifecycle, Application History, Cost Usage, Settings & Security UI
- [x] Phase 8: Android installable PWA (`manifest.webmanifest`, `sw.js`, icons, mobile drawer), `render.yaml`, `docs/DEPLOYMENT.md`

## Remaining User Actions (Cloud Provisioning)
- [ ] Configure `.env` locally (or Render/Supabase/S3 secrets in cloud) using `.env.example` and `docs/DEPLOYMENT.md`
- [ ] Provision Supabase PostgreSQL, private AWS S3 bucket, and Render blueprint (`render.yaml`), then run post-deploy smoke test on live HTTPS URL
