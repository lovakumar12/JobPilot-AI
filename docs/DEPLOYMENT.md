# JobPilot AI — Deployment & Security Guide

This guide covers deploying **JobPilot AI** at minimal cost using **Render** (Backend + Static Frontend), **Supabase PostgreSQL**, and **Private AWS S3** — plus an optional AWS-only alternative without changing application code.

> **Important:** Never commit `.env`, API keys, database URLs, or AWS credentials to GitHub. Configure all secrets in your hosting provider's secret manager.

---

## 1. Prerequisites & Password Hash

1. Push the repository to a private GitHub repository.
2. Generate your single-user Argon2id password hash locally (inside Docker or Python):
   ```bash
   docker compose run --rm --no-deps backend python scripts/hash_password.py
   ```
3. Generate a strong `APP_SECRET_KEY` (at least 32 random bytes, e.g., `openssl rand -hex 32`).

---

## 2. Database Setup (Supabase PostgreSQL Free Tier)

1. Create a new Supabase project in your nearest region (e.g., `ap-south-1` Mumbai).
2. Copy the **Connection String (URI)** (Session pooler or direct Postgres with SSL) and format it for SQLAlchemy + `psycopg`:
   ```text
   postgresql+psycopg://postgres:<PASSWORD>@<HOST>:5432/postgres?sslmode=require
   ```
3. The backend container automatically executes `alembic upgrade head` on startup, creating all tables (`0001` through `0005`).
4. **Backups:** Enable Supabase automated backups or download periodic JSON snapshots from the in-app **Security -> Download JSON Backup** button (`GET /api/v1/security/backup`), and run `pg_dump` before major upgrades.

---

## 3. Private Document Storage (AWS S3)

1. Create a private S3 bucket (e.g., `jobpilot-private-docs-<unique>`) with **Block All Public Access = ON** and **Default Encryption = SSE-S3 (AES256)**.
2. **Never use AWS root credentials.** Create a dedicated least-privilege IAM user (or IAM role when running on AWS) with permissions scoped strictly to that bucket:
   ```json
   {
     "Version": "2012-10-17",
     "Statement": [
       {
         "Effect": "Allow",
         "Action": ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"],
         "Resource": "arn:aws:s3:::YOUR_BUCKET_NAME/*"
       }
     ]
   }
   ```
3. Set `STORAGE_BACKEND=s3`, `AWS_S3_BUCKET`, `AWS_REGION`, `AWS_ACCESS_KEY_ID`, and `AWS_SECRET_ACCESS_KEY` in Render secrets. All resume previews and tailored document downloads use short-lived presigned URLs (`S3_SIGNED_URL_EXPIRE_SECONDS=300`).

---

## 4. Render Deployment (Blueprint `render.yaml`)

1. In Render Dashboard, choose **New -> Blueprint** and select your GitHub repo (`render.yaml` is included at the repository root).
2. Fill in the `sync: false` secrets for `jobpilot-ai-api`:
   - `APP_SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD_HASH`
   - `DATABASE_URL` (Supabase URI)
   - `AWS_S3_BUCKET`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`
   - `CORS_ORIGINS=https://<your-render-frontend>.onrender.com`
   - Optional job/AI keys (`JSEARCH_API_KEY`, `SERPAPI_API_KEY`, `ADZUNA_*`, `GEMINI_API_KEY`, `GREENHOUSE_API_KEY`, `LEVER_API_KEY`)
3. Set `VITE_API_BASE_URL=https://<your-render-api>.onrender.com/api/v1` on `jobpilot-ai-web`.
4. **Playwright Memory Note:**
   - Render's 512 MB free instance cannot reliably launch headless Chromium alongside FastAPI. Keep `PLAYWRIGHT_AUTOFILL_ENABLED=false` on 512 MB instances (ATS APIs + preparation + manual queue work cleanly in <200 MB), OR use a Render Standard (`>=2 GB RAM`) instance / local Docker Compose runner for Tier-2 Playwright form filling.

---

## 5. Installing on Android (PWA)

1. Open your HTTPS deployed URL (`https://<your-render-frontend>.onrender.com`) in **Chrome on Android**.
2. Tap the browser menu (**⋮**) -> **Install app** (or **Add to Home screen**).
3. JobPilot AI launches in standalone app mode with bottom navigation and full mobile drawer access.

---

## 6. Post-Deploy Verification Checklist

Before treating deployment as complete, test the live HTTPS URL end-to-end:
1. `GET https://<api>/api/v1/health` returns `200 {"status": "ok"}`.
2. `GET https://<api>/api/v1/health/ready` returns `200 {"status": "ready", "database": "connected"}`.
3. Sign in on the frontend, upload a PDF resume, confirm presigned S3 preview loads, verify Candidate Vault, run a job search, evaluate matches, prepare an application packet, and verify the **Security** page shows `STORAGE_BACKEND: S3` with no raw keys exposed.

---

## 7. Optional AWS-Only Deployment Alternative

Without rewriting any application code:
- **Backend:** Deploy the root `Dockerfile` on **AWS App Runner** or **ECS Fargate** (`>=1 vCPU / 2 GB RAM` for Playwright Chromium) with an attached IAM Task Role for S3 (no static `AWS_ACCESS_KEY_ID` needed).
- **Database:** **Amazon RDS PostgreSQL** (via `DATABASE_URL`).
- **Frontend:** Build `frontend/dist` and host on **S3 + CloudFront** (HTTPS) with SPA fallback `404 -> /index.html`.
