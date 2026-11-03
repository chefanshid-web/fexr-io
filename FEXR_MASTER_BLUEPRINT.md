# Fexr.io - Master Project Blueprint & Status Log

## 0. AI AGENT DIRECTIVE (READ FIRST)
**File Path Lock:** This file is located at `C:\Users\DELL\OneDrive\Desktop\open montage\OpenMontage-main\projects\FEXR_MASTER_BLUEPRINT.md`.
**Agent Protocol:** 
1. Before writing any code, read this blueprint to understand the current project state.
2. Every time a major feature is completed, you MUST update Section 9 (Project Status Log) in this file.
3. If the chat history is lost, this file is the single source of truth.

---

## 1. Project Overview
**Project Name:** Fexr.io
**Core Purpose:** An AI Career Co-Pilot for the GCC (Gulf Cooperation Council) market.
**The Problem:** Existing tools (LazyApply, Sonar) spam applications via bots, violating platform ToS and getting users banned. Job seekers also fail at the ATS (Applicant Tracking System) stage due to poorly optimized CVs.
**The Solution:** Fexr.io is an "Assessment-First" preparation engine. We do not auto-submit. We use 5 specialized AI Bots to analyze the JD, generate a tailored ATS-optimized CV, cover letter, assessment prep pack, company brief, and direct outreach drafts. The user remains in control and submits manually.

---

## 2. Technical Stack & Architecture
- **Backend:** Python 3.11, FastAPI (async), SQLAlchemy 2.0.
- **Database:** PostgreSQL 16 (Docker), SQLite (for local Pytest).
- **Queue/Cache:** Redis 7 (for background tasks and session management).
- **Frontend:** Next.js 14 (App Router), React, TypeScript, Tailwind CSS.
- **AI Engine:** Google Gemini API (`google-genai` SDK).
  - `gemini-2.5-flash`: Used for fast parsing and structured JSON extraction.
  - `gemini-2.5-pro`: Used for complex generation (CV, Cover Letter, Prep Packs).
- **Payments:** Stripe (Global) & Tap Payments (GCC: Mada, KNET, Benefit).
- **Authentication:** JWT (Stored in localStorage) + Google OAuth 2.0.
- **Deployment Ready:** Fully Dockerized (`Dockerfile`, `docker-compose.yml`).

---

## 3. The 5-Bot AI Pipeline

### **Bot 1: Head Bot (Orchestrator)**
- **Role:** Manages the pipeline lifecycle.
- **Function:** When Bot 4 finishes generating assets, Bot 1 checks the user's `NotificationPreferences`. If enabled, it triggers the `EmailService` to send a secure link to the user's verified email. It logs every dispatch in the `EmailDeliveryLog`.

### **Bot 2: Questionnaire Bot (Intake)**
- **Role:** Candidate Data Ingestion.
- **Function:** Parses uploaded CVs (PDF/DOCX) using Gemini Vision. Extracts skills, experience, and education into structured JSON. Also accepts manual form inputs.
- **Smart Feature:** Includes "Career Pivot" fields (`target_job_title`, `target_industry`) to align the CV with the user's desired new role.

### **Bot 3: Matcher Bot (Analysis)**
- **Role:** Job Description vs. Profile Analysis.
- **Function:** Compares the JD to the user's profile. Outputs:
  1. A Fit Score (0-100%).
  2. Matched Skills (Green).
  3. Missing Skills (Red).
  4. Predicted Assessments (e.g., HireVue, HackerRank, SHL).
  5. `transferable_skills`: Skills inferred from the user's education/experience that match the JD.

### **Bot 4: Prep Bot (Generation Engine)**
- **Role:** Concurrent Multi-Asset Synthesis.
- **Function:** Uses a `ThreadPoolExecutor` to run 4 LLM calls simultaneously (taking ~4 seconds total).
  - **Asset 1: ATS CV:** Rewrites experience bullets using the Google XYZ formula, injecting JD keywords naturally.
  - **Asset 2: Cover Letter:** 250-word STAR-method letter.
  - **Asset 3: Prep Pack:** Likely interview questions and STAR drafts.
  - **Asset 4: Company Brief:** 1-paragraph intel and 2 smart questions to ask the interviewer.

### **Bot 5: Outreach Bot (The Sniper)**
- **Role:** High-Velocity GCC Outreach.
- **Function:** Extracts the Hiring Manager's contact info. Generates 3 distinct drafts:
  1. WhatsApp (Max 50 words, highly direct).
  2. LinkedIn DM (Max 100 words, professional).
  3. Cold Email (Max 150 words).
- **The Legal Trick:** Fexr.io does **not** auto-send these. It provides `wa.me` and `mailto` deep links so the *user* clicks and sends it from their own phone/app.

---

## 4. Database Schema (PostgreSQL)

### Core Tables
- **`users`**: `id`, `email`, `hashed_password`, `credits`, `plan_type`, `subscription_expires_at`, `auth_provider`, `google_subject`, `email_verified`, `is_admin`.
- **`profiles`**: `id`, `user_id`, `first_name`, `last_name`, `skills` (JSONB), `experience` (JSONB), `education` (JSONB), `target_job_title`, `target_industry`, `target_company_type`, `transferable_skills` (JSONB).
- **`job_applications`**: `id`, `user_id`, `job_posting_id`, `status`, `fit_score`, `matched_skills`, `missing_skills`, `predicted_assessments`, `line_manager_info` (JSONB), `has_unlocked_manager`.
- **`job_postings`**: `id`, `user_id`, `job_title`, `company_name`, `description_text`, `source_url`.

### Asset & Logging Tables
- **`prepared_assets`**: `id`, `application_id`, `asset_type` (cv, cover_letter, prep_pack, brief, outreach_whatsapp, outreach_linkedin, outreach_email), `content_text`, `content_json`, `ats_score`.
- **`email_delivery_logs`**: `id`, `user_id`, `application_id`, `recipient_email`, `status` (queued, sent, failed), `provider_message_id`, `error_message`.
- **`credit_ledger`**: `id`, `user_id`, `amount`, `balance_after`, `reason`. (Strict append-only ledger to prevent double-charging).
- **`payment_transactions`**: `id`, `user_id`, `provider` (stripe, tap), `amount`, `status`, `idempotency_key`.

---

## 5. Frontend UI Blueprint (Screen by Screen)

### Screen 1: Login / Auth (`/login`)
- **Elements:** Email/Password form, Toggle for Signup/Login, Visual Mock Google Login fallback.
- **Buttons:**
  - `Continue with Google`: Calls `POST /auth/google`.
  - `Sign in with Mock Google (Dev Fallback)`: Instant local dev token.
  - `Log In` / `Create Account`: Calls `POST /auth/login` or `/register`.
- **Logic:** Stores JWT in localStorage. Redirects admin to `/admin`, standard user to `/dashboard`.

### Screen 2: Onboarding (`/onboarding`)
- **Elements:** 3-step form.
  - Step 1: Choice (Upload CV drag-and-drop vs. Build from Scratch).
  - Step 2: Target Pivot (Job Title, Industry, Company Type, GCC Countries).
  - Step 3: Experience & Education (Textareas & structured JSON).
- **Buttons:**
  - `Upload CV Area`: Calls `POST /api/v1/intake/parse-cv`. Auto-fills form and infers target title.
  - `Complete Profile`: Calls `POST /api/v1/intake/submit`. Redirects to `/dashboard`.

### Screen 3: Main Dashboard (`/dashboard`)
- **Elements:** Top Navbar (Credits, Pulse animation, Top Up), Job Analysis Form (Bot 3), Application Pipeline (Cards with Fit Score rings), Community & Analytics tabs.
- **Buttons:**
  - `Analyze Match`: Calls `POST /api/v1/applications/analyze`. Deducts 1 credit.
  - `Generate Package`: Calls `POST /api/v1/applications/{id}/prepare`. Triggers Bot 4.
  - `View Package`: Opens the Detail Modal.

### Screen 3b: Package Detail Modal (Overlay)
- **Elements:** Tabs for [CV] [Cover Letter] [Prep Pack & Simulator] [Role Brief] [Line Manager].
- **Buttons:**
  - `Copy to Clipboard`: Copies the text of the active tab.
  - `Email Me This Package`: Calls `POST /api/v1/applications/{id}/email` (strictly disabled while analyzing/preparing).
  - `Send via WhatsApp`: Opens `wa.me` deep link with the drafted message.
  - `Send LinkedIn Message`: Opens LinkedIn profile URL.
  - `Unlock Details ($1)`: Unlocks direct contact & 3-sentence hook.

### Screen 4: Account Settings (`/settings`)
- **Elements:** Verified Email display, Notification toggles.
- **Buttons:**
  - `Save Preferences`: Calls `PATCH /api/v1/users/me/preferences`.
  - `Delete Account`: Calls `DELETE /api/v1/users/me`.
  - `Sign Out`: Clears JWT.

### Screen 5: Admin Dashboard (`/admin`)
- **Access:** Only if `is_admin = True`.
- **Elements:** Header, User search filter, God Mode toggle, User table, Support Tickets / Disputes.
- **Buttons:**
  - `+100 Credits`: Instantly tops up user credits.
  - `Make Admin`: Promotes user to admin.
  - `Refund & Resolve`: Automatically refunds $1 fee and closes dispute ticket.

---

## 6. Security & Compliance (The Non-Negotiables)
1. **Zero Scraping:** We never crawl LinkedIn or Indeed. The user pastes the JD.
2. **Zero Credential Custody:** We never ask for the user's LinkedIn/Gmail password.
3. **No Auto-Submission:** Fexr.io prepares the assets. The user clicks "Apply" themselves.
4. **No Fabrication:** The LLM is strictly grounded via RAG. It will infer *transferable skills*, but it will never invent a fake company or degree.
5. **Atomic Ledger:** Every credit movement writes a `CreditLedger` row with a `SELECT ... FOR UPDATE` lock. No double-charging.
6. **Idempotent Webhooks:** Stripe/Tap webhooks check the `idempotency_key` to prevent duplicate credit grants.

---

## 7. Deployment Strategy
- **Backend:** Google Cloud Run (via `gcloud builds submit`) or VPS Docker. Requires `DATABASE_URL`, `GEMINI_API_KEY`, `STRIPE_SECRET_KEY`, `GOOGLE_CLIENT_ID`, `APOLLO_API_KEY`, `HUNTER_API_KEY`, `RESEND_API_KEY`.
- **Frontend:** Vercel. Requires `NEXT_PUBLIC_API_URL` and `NEXT_PUBLIC_GOOGLE_CLIENT_ID`.
- **Database:** Supabase (Managed PostgreSQL) with connection pooling.

---

## 8. How to Command Antigravity in the Future
When starting a new chat session, paste this file and use this prompt:
> "Here is `FEXR_MASTER_BLUEPRINT.md`. Read this to understand the full architecture. We are currently on Step [X]. Please execute the next step according to the blueprint. Do not write code outside the scope of the current step. Run the Pytest suite after making changes."

---

## 9. Project Status Log

### ✅ Completed & Fully Verified (Verified by 45 Passing Pytest Tests & 0 TS Errors)
- **Backend Database Models & Alembic Migrations:** PostgreSQL models with `CreditLedger`, `EmailDeliveryLog`, `SupportTicket`, `UnlockTransaction`.
- **FastAPI Routers:** Auth, Intake, Applications, Payments (Stripe/Tap webhooks), Admin endpoints.
- **JWT Authentication & Google OAuth 2.0:** With mock fallback token support (`mock_google_id_token_dev`).
- **5-Bot AI Pipeline:** Head, Questionnaire (CV Upload Parsing with Gemini Vision), Matcher, Prep (ThreadPoolExecutor concurrent assets), Outreach/NetworkBot (Apollo + Hunter).
- **Email Delivery Service:** Resend API integration with mock fallback and database dispatch logging.
- **Frontend UI Client & Full Screen Implementations:**
  - `/login`: Form auth, Google OAuth, dev fallback, admin routing.
  - `/onboarding`: PDF/DOCX drag-and-drop parser, Target Career Pivot & Role Positioning controls.
  - `/dashboard`: Application pipeline, interactive fit-score rings, asset modal, line manager unlock ($1), strict email gates with live auto-refresh polling.
  - `/simulator`: Gemini-powered interactive interview simulation mode.
  - `/admin`: God Mode user management (+100 credits, make admin) and support ticket dispute resolution.
- **Next.js Production Build:** 10/10 routes compiled with 0 TypeScript/lint errors.
- **Backend Pytest Suite:** All 45 unit, integration, and E2E tests passing in Docker (`docker exec fexr_api pytest -v`).
- **Architectural & Mathematical Audit:** REA forensic analysis of High-Velocity Sniper Outreach (`wa.me` compliance, unit economics, Gemini concurrency limits).
- **Frontend UI for Bot 5 Sniper Outreach:** COMPLETE. Implemented dedicated Outreach Sniper tab in Package Detail Modal with 3 distinct tailored pitches: WhatsApp (<50 words) with deep link (`wa.me`), LinkedIn InMail (<100 words) with direct profile redirect and copy button, and Executive Email (<150 words) with pre-encoded `mailto:` deep link.
- **5-Day Cadence Tracker:** COMPLETE. Backend `POST /applications/{id}/mark-outreach` updates `JobApplication.status` to `OUTREACH_SENT` and persists `outreach_sent_at`. Frontend dynamic status badge alerts the candidate when outreach is pending or when > 5 days have elapsed ("⚠️ Follow-up Needed: Send a polite check-in").
- **Dual-Credit Wallet System & Localized AED Pricing:** COMPLETE & VERIFIED.
  - **Database Migration:** Added `vacancy_credits` (default 1) and `contact_credits` (default 0) to `users` with backward-compatible `credits = synonym("vacancy_credits")`. Added `wallet_type` to `credit_ledger`. Added `purchase_tier`, `vacancy_credits_granted`, `contact_credits_granted` to `payment_transactions` with default currency `AED`.
  - **Pricing Architecture (AED):** 1 Vacancy: 10 AED; 5 Vacancies: 25 AED; 10 Vacancies + 10 Free Contacts: 49 AED (Save 50 AED); Unlimited Monthly Career Co-Pilot: 99 AED/mo (Unlimited Vacancy runs + 20 Contact Credits/mo bonus); 1 Contact Unlock: 5 AED.
  - **Ledger & Metered Logic:** Atomic transactions with `SELECT ... FOR UPDATE`. Pro subscription bypasses vacancy analysis but contact credit consumption remains strictly metered.
  - **Frontend UI Integration:** Dual-wallet navbar pills (`[🎯 Vacancies: X]`, `[📇 Contacts: Y]`), updated button micro-copy (`Analyze Match (1 Vacancy Credit) →`, `🔒 Unlock Details (1 Contact Credit / 5 AED)`), and 4-tier AED modal supporting both Stripe and Tap.
  - **Verification:** 47/47 Pytest tests passing in Docker (`docker exec fexr_api pytest -v`) and 10/10 Next.js routes built with 0 TypeScript errors (`npm run build`).
- **Spring Cleaning & Repository Hardening:** COMPLETE & VERIFIED.
  - Safely purged obsolete early manual integration script (`test_e2e.py`), superseded by the 47 automated Pytest tests in `tests/`.
  - Purged host Python 3.10 bytecode caches (`__pycache__`) and local test caches (`.pytest_cache`), ensuring strict runtime isolation within Docker Python 3.11.
  - Purged frontend incremental compilation build artifacts (`frontend/tsconfig.tsbuildinfo`).
  - Preserved all active core assets (all 5 AI Bots, 5 business services, 10 API routes, 10 frontend pages, 4 components, and the full Alembic migration chain).
  - Post-cleaning verification: 47/47 Pytest tests passing (`docker exec fexr_api pytest -v`) and 10/10 Next.js routes built with 0 errors (`npm run build`).
- **Zero-Cost Production Deployment Readiness:** COMPLETE & VERIFIED.
  - **Docker & Cloud Run/Render Optimization:** Updated `Dockerfile` with dynamic port binding (`${PORT:-8000}`) and health check fallback.
  - **Render Infrastructure as Code:** Generated `render.yaml` configuring Docker web service on free tier, `/health` health checks, and secure environment variable specs.
  - **Database Dialect Normalization:** Added Pydantic field validator in `config.py` normalizing `postgres://` and `postgresql://` into `postgresql+psycopg2://` for Neon pooled connection strings.
  - **CORS Regex Support:** Added `^https:\/\/.*\.vercel\.app$` regex in `main.py` enabling seamless communication from Vercel preview and production environments.
  - **Comprehensive Production Runbook:** Created `DEPLOYMENT_GUIDE.md` detailing step-by-step setup for Neon (PostgreSQL), Upstash (Redis), Resend (Email), Render (FastAPI Docker), Vercel (Next.js), Alembic migrations, and UptimeRobot keep-awake monitoring.
  - **GitHub Repository Pushed:** COMPLETE. Pushed branch `main` to `https://github.com/chefanshid-web/fexr-io.git`.
  - **Final Verification:** 47/47 Pytest tests passed in 9.37s.

### 🚀 Production Deployment Live Checklist
- [ ] Neon PostgreSQL 16 provisioned & pooled connection string copied.
- [ ] Upstash Redis 7 provisioned & `rediss://` TLS URI copied.
- [ ] Resend API key generated and domain verified.
- [ ] Render Blueprint launched via `render.yaml` with environment variables.
- [ ] Alembic migrations executed: `alembic upgrade head`.
- [ ] Vercel frontend deployed with `NEXT_PUBLIC_API_URL` pointing to Render.
- [ ] UptimeRobot 5-minute health check monitor activated on `/health`.
