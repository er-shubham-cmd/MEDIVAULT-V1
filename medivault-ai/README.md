# MediVault AI

> **"Your Health History. Your AI Assistant. Better Healthcare Decisions."**

MediVault AI is a full-stack personal digital healthcare management platform that combines a private medical document vault, real OCR & AI medical report analysis, a consent-gated RAG health assistant with emergency escalation, chronological medical timeline, medicine management, health analytics, secure expiring doctor record sharing, and India DPDP Act 2023 privacy-by-design controls.

> **Important Medical Safety Notice:** MediVault AI is a health-information and decision-support platform only. It does **not** diagnose diseases, prescribe medications, or replace qualified clinical evaluation or emergency care. In India, dial **112** (National Emergency) or **108** (Ambulance) for medical emergencies.

---

## Architecture Overview

| Layer | Implementation |
|---|---|
| **Backend API** | FastAPI (Python 3.11), Pydantic validation, scrypt password hashing, RFC 7519 HS256 JWT with server-side revocation, HMAC-SHA256 signed private document URLs, sliding-window rate limiting, audit logging |
| **Frontend** | Next.js 14 + React 18 + TypeScript + Tailwind CSS + Lucide Icons (`frontend/`) **plus** a zero-build responsive full-stack web app served directly by FastAPI (`backend/static/index.html`) |
| **Database** | 19-table relational schema with PostgreSQL/Supabase Row-Level Security migration (`database/migrations/001_initial_schema.sql`) and SQLite local migration (`database/migrations/001_initial_schema_sqlite.sql`) |
| **OCR & Document Processing** | `pypdf` for PDFs + `pytesseract` (Tesseract 5) & `Pillow` for JPG/JPEG/PNG images, magic-byte signature validation, prompt-injection sanitization, low-quality manual-review flagging |
| **AI & RAG Engine** | Official Google Gen AI SDK (`google-genai`) when `GEMINI_API_KEY` is configured, with a clearly labeled `demo_offline` deterministic fallback mode when no key is set |

---

## Quick Start (Local Development)

### 1. Configure Environment Variables

```bash
cp .env.example .env
```

Edit `.env` and set strong random values for `JWT_SECRET_KEY` and `SIGNED_URL_SECRET`. Add `GEMINI_API_KEY` to enable live Gemini API responses (leaving it blank runs the clearly labeled Offline/Demo Analysis Mode).

### 2. Run the Backend + Built-In Responsive Web App

```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open **http://localhost:8000** for the complete interactive MediVault AI web app, or **http://localhost:8000/docs** for interactive OpenAPI/Swagger documentation.

### 3. Run the Next.js TypeScript Frontend (Optional Separate Dev Server)

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:3000** (automatically proxies `/api/*` to `http://localhost:8000`).

---

## Environment Variables Reference

| Variable | Required | Description |
|---|---|---|
| `APP_ENV` | Yes | `development` or `production` (production enforces explicit secrets) |
| `JWT_SECRET_KEY` | Prod | Secret key for signing HS256 JWT session tokens |
| `SIGNED_URL_SECRET` | Prod | Separate secret key for signing time-limited private file URLs |
| `DATABASE_URL` | Yes | `sqlite:///./data/medivault.db` locally or `postgresql://...` in production |
| `STORAGE_DIR` | Yes | Private directory for storing uploaded medical documents |
| `MAX_UPLOAD_SIZE_MB` | No | Maximum upload size in MB (default `15`) |
| `GEMINI_API_KEY` | Optional | Server-side Google Gemini API key (`google-genai` SDK) |
| `GEMINI_MODEL` | No | Gemini model ID (default `gemini-2.5-flash`) |
| `ADMIN_BOOTSTRAP_EMAIL` | Optional | Initial platform admin email (telemetry only, no patient record access) |
| `ADMIN_BOOTSTRAP_PASSWORD` | Optional | Initial platform admin password |

---

## Running the Automated QA & Security Test Suite

```bash
python3 tests/test_medivault_e2e.py
# Or with pytest:
pytest -v tests/test_medivault_e2e.py
```

---

## Production Deployment Checklist

1. Apply `database/migrations/001_initial_schema.sql` to your managed PostgreSQL / Supabase instance and enable Row-Level Security (RLS).
2. Configure HTTPS/TLS termination (reverse proxy or cloud load balancer) and encrypted-at-rest object storage (e.g., Supabase Private Storage or GCS/S3 with KMS).
3. Set `APP_ENV=production`, strong `JWT_SECRET_KEY`, `SIGNED_URL_SECRET`, and server-side `GEMINI_API_KEY`.
4. Configure automated encrypted database backups and review audit log retention in line with applicable Indian healthcare and DPDP Act 2023 requirements.
