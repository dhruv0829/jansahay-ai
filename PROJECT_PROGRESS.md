# PROJECT_PROGRESS.md — JanSahay / Yojana Sahayak

**Last Updated:** 2026-12-17
**Workspace:** `C:\Users\Dhruv\Downloads\jansahay-ai-completed`
**Current Phase:** Phase 3 — Authentication, Mobile OTP Verification, Rate Limiting & RBAC (Complete)

---

## Completed Work

### Phase 1 & Phase 2A — Live Supabase PostgreSQL Integration
- Connected to live Supabase PostgreSQL (`aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres`) via `backend/.env`.
- Cleaned duplicate placeholder lines in `backend/.env`.
- Verified dual PostgreSQL schemas (`schemes` and private `credentials` with `anon`/`authenticated` `USAGE` = `False`).
- Verified `/api/health` returns live `postgresql` connection status and `migrate_sqlite_to_supabase.py` reports `ALREADY_MIGRATED` without dropping or overwriting existing Supabase rows.

### Phase 3 — Authentication & Authorization
1. **User Model & Live Supabase Schema Migration (`session.py`, `models.py`, `main.py`):**
   - Added `role` (`citizen`, `scheme_manager`, `admin`), `phone_number`, and `is_phone_verified` columns to `credentials.users` via idempotent `ensure_phase3_schema_migrations()`.
   - Added `credentials.otp_verifications` and `credentials.refresh_tokens` tables while preserving `credentials` privacy lockdown.
2. **Mobile OTP, Rate Limiting, Refresh Tokens & Password Recovery (`auth_service.py`, `auth.py`, `schemas/auth.py`):**
   - Indian mobile number normalization (`+91XXXXXXXXXX`), HMAC-SHA256 hashed OTP storage (never plaintext), 5-min expiry, 60s resend cooldown, 5-attempt cap.
   - Sliding-window rate limiter (`429 Too Many Requests` + `Retry-After`) on login, OTP, and password reset endpoints.
   - Refresh token rotation (`/api/auth/refresh`) and DB revocation on `/api/auth/logout` and password reset.
   - Endpoints: `/api/auth/otp/send`, `/api/auth/otp/verify`, `/api/auth/register-mobile`, `/api/auth/login-otp`, `/api/auth/password-reset/request`, `/api/auth/password-reset/confirm`, `/api/auth/refresh`.
3. **Role-Based Access Control (`admin.py`, `schemas/admin.py`, Frontend):**
   - Implemented `get_scheme_manager_user` (`scheme_manager` or `admin`) for scheme catalog/verification endpoints and `get_admin_user` (`admin` only) for user access management, reimport, and audit logs.
   - Updated `AuthContext.jsx`, `LoginPage.jsx`, `RegisterPage.jsx`, `Sidebar.jsx`, and `App.jsx` with Mobile OTP login/registration, password recovery, and staff route guards.

---

## Modified & Created Files (Phase 3)
- `PROJECT_PROGRESS.md` *(new)*
- `backend/.env` *(cleaned duplicate placeholder lines)*
- `backend/app/database/session.py`
- `backend/app/models/models.py`
- `backend/app/main.py`
- `backend/app/schemas/auth.py`
- `backend/app/schemas/admin.py`
- `backend/app/services/auth_service.py`
- `backend/app/api/auth.py`
- `backend/app/api/admin.py`
- `backend/tests/test_phase3_auth_rbac.py` *(new)*
- `frontend/src/context/AuthContext.jsx`
- `frontend/src/components/Sidebar.jsx`
- `frontend/src/App.jsx`
- `frontend/src/pages/LoginPage.jsx`
- `frontend/src/pages/RegisterPage.jsx`

---

## Pending Work
- **Phase 4:** Expand schemes & admin scheme edit/deactivate/approval workflow.
- **Phase 5:** Hybrid Multilingual RAG + Ragas 50-question evaluation benchmark.
- **Phase 6–9:** Scheme comparison, feedback system, Langfuse LLM monitoring, caching, and UI/UX polish.

---

## Next Implementation Step
Begin **Phase 4 & 5** (Scheme Catalog Expansion + Hybrid Multilingual RAG & Evaluation) in `C:\Users\Dhruv\Downloads\jansahay-ai-completed`.
