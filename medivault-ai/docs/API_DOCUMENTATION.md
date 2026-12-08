# MediVault AI — REST API Documentation

All protected endpoints require `Authorization: Bearer <JWT>` and strictly enforce per-user data isolation on the server.

## 1. Authentication & DPDP Privacy (`/api/auth`)
- `POST /api/auth/register` — Register a new patient account with explicit DPDP consent preferences.
- `POST /api/auth/login` — Authenticate with email/password and receive an HS256 JWT.
- `POST /api/auth/logout` — Revoke the current JWT (`jti`) server-side.
- `POST /api/auth/verify-email?token=...` — Verify user email address.
- `POST /api/auth/forgot-password` — Issue a time-limited, hashed password reset token.
- `POST /api/auth/reset-password` — Complete password reset (single-use token).
- `GET /api/auth/me` — Retrieve authenticated account, profile, and consent states.
- `PUT /api/auth/profile` — Update personal health profile metadata.
- `GET /api/auth/consents` & `PUT /api/auth/consents` — View and toggle DPDP consents (`health_data_storage`, `ai_history_access`, `ocr_processing`, `doctor_sharing`).
- `GET /api/auth/export-data` — Download complete JSON portability export of user's own records.
- `DELETE /api/auth/account` — Permanent right-to-erasure deletion of account, database records, and private vault files.

## 2. Personal Health Dashboard (`/api/dashboard`)
- `GET /api/dashboard/summary` — Aggregated counts, profile, conditions, allergies, vaccinations, consultations, reminders, recent activity, and `has_demo_data` flag.
- `POST /api/dashboard/conditions` & `DELETE /api/dashboard/conditions/{id}`
- `POST /api/dashboard/allergies` & `DELETE /api/dashboard/allergies/{id}`
- `POST /api/dashboard/vaccinations`
- `POST /api/dashboard/consultations`
- `POST /api/dashboard/demo-seed` & `DELETE /api/dashboard/demo-seed` — Opt-in/clear clearly marked `[DEMO]` synthetic sample data.

## 3. Personal Medical Vault & AI Document Analyzer (`/api/vault`)
- `POST /api/vault/documents` — Multipart upload (`PDF`, `JPG`, `JPEG`, `PNG`) with binary magic-byte validation and size limit.
- `GET /api/vault/documents?q=&category=&sort=` — Search, filter, sort, and generate time-limited signed download URLs.
- `GET /api/vault/documents/{doc_id}` — Document details + latest extraction record.
- `GET /api/vault/documents/{doc_id}/download?sig=&uid=&inline=` — Controlled private file delivery verified by HMAC signature.
- `DELETE /api/vault/documents/{doc_id}` — Delete document metadata and stored private file.
- `POST /api/vault/documents/{doc_id}/analyze?explain_simple=true` — Run OCR (`pypdf`/`pytesseract`), prompt-injection sanitization, measurement extraction, and AI explanation while leaving the original file untouched.
- `POST /api/vault/documents/{doc_id}/confirm-extraction` — Save user-reviewed/edited extracted facts and optionally push confirmed measurements to Health Analytics.

## 4. MediVault AI Health Assistant (`/api/assistant`)
- `POST /api/assistant/chat` — Consent-gated RAG symptom assistant returning reply, `emergency_flagged`, `retrieved_records` inspector list, and structured doctor-ready summary.
- `GET /api/assistant/conversations` & `GET /api/assistant/conversations/{id}` & `DELETE /api/assistant/conversations/{id}`

## 5. Timeline & Medicine Management (`/api/timeline`, `/api/medications`, `/api/reminders`)
- `GET/POST /api/timeline`, `PUT/DELETE /api/timeline/{event_id}`
- `GET/POST /api/medications`, `PATCH /api/medications/{med_id}/status`, `DELETE /api/medications/{med_id}`
- `PATCH /api/reminders/{reminder_id}` — Mark reminder `taken`, `missed`, or `skipped`.

## 6. Health Analytics & Doctor Record Sharing (`/api/analytics`, `/api/shares`)
- `GET/POST /api/analytics/measurements`, `DELETE /api/analytics/measurements/{id}`
- `POST /api/shares` — Create expiring, access-code-protected share link for explicitly selected owned documents.
- `GET /api/shares` — View sharing history and access counts.
- `POST /api/shares/{share_id}/revoke` — Immediately revoke a share link.
- `POST /api/shares/public/{share_token}/verify` — Doctor portal verification returning ONLY explicitly shared documents.
- `GET /api/shares/public/{share_token}/documents/{doc_id}/download?sig=` — Share-scoped signed document download.

## 7. Platform Administration (`/api/admin`)
- `GET /api/admin/overview` — RBAC-protected (`role == 'admin'`) operational telemetry and audit logs. Strictly zero access to patient medical documents or chat contents.
- `PATCH /api/admin/users/{user_id}/status?is_active=...` — Activate or deactivate an account.
