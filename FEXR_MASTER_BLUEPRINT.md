# √ FLEXIR.AI - Master Project Blueprint

## 0. AI AGENT DIRECTIVE (SINGLE SOURCE OF TRUTH)
**File Location:** `C:\Users\DELL\OneDrive\Desktop\open montage\OpenMontage-main\projects\FEXR_MASTER_BLUEPRINT.md`  
**Repository Working Copy:** `C:\Users\DELL\.gemini\antigravity\scratch\fexr-io\FEXR_MASTER_BLUEPRINT.md`

> [!IMPORTANT]
> **MANDATORY FOR ALL AI AGENTS & PAIR PROGRAMMERS:**
> This blueprint is the **absolute single source of truth** for FLEXIR.AI. 
> 1. You MUST read this document thoroughly before writing, modifying, or refactoring any code.
> 2. Whenever an architectural change, endpoint, or feature is added, updated, or deprecated, you MUST update this document in the same commit.
> 3. If chat session context is lost or compacted, this document serves as the full specification and trajectory restore point.
> 4. Never invent dependencies, change pricing logic, bypass the dual-credit ledger, or violate compliance guidelines specified herein.

---

## 1. Project Overview
**Product Name:** FLEXIR.AI  
**Positioning:** Assessment-First AI Career Co-Pilot for the Gulf Cooperation Council (GCC) market (UAE, Saudi Arabia, Qatar, Kuwait, Bahrain, Oman).

### The Problem
Traditional job-search automation platforms (e.g., LazyApply, Sonar) employ aggressive automated form-fill bots that spam job boards indiscriminately. This violates platform Terms of Service (LinkedIn, Indeed, Bayt), triggers instant account bans, floods employers with low-quality submissions, and burns candidate reputations. Furthermore, over 75% of qualified GCC candidates fail initial ATS screeners or AI video assessments (HireVue, SHL, HackerRank) due to misaligned CV structures and lack of localized interview preparation.

### The Solution: The "Assessment-First" Engine
FLEXIR.AI does **not** auto-submit applications. Instead, it operates as an intelligent preparation engine that empowers the candidate:
1. **Grounded Tailoring:** Ingests the candidate's verified profile and parses target Job Descriptions (JDs).
2. **Concurrent Synthesis:** Uses a 5-Bot AI pipeline powered by Google Gemini to analyze fit, predict assessment tests, rewrite ATS-optimized CVs using the Google XYZ formula, synthesize STAR-method cover letters, generate interview prep packs, and provide role briefs.
3. **Sniper Outreach:** Identifies verified hiring managers and drafts localized outreach hooks across WhatsApp, LinkedIn InMail, and Executive Email, providing direct deep links (`wa.me`, `mailto:`) so the candidate sends them directly from their personal accounts.
4. **Manual Submission Ownership:** The candidate reviews and submits their optimized package directly to the employer, guaranteeing 100% compliance with platform rules.

---

## 2. Live Production URLs
- **Web Application (Frontend):** [https://frontend-opal-tau-20.vercel.app](https://frontend-opal-tau-20.vercel.app)
- **API Server (Backend):** [https://fexr-io.onrender.com](https://fexr-io.onrender.com)
- **API Health Check:** [https://fexr-io.onrender.com/health](https://fexr-io.onrender.com/health)
- **Interactive API Documentation:** [https://fexr-io.onrender.com/docs](https://fexr-io.onrender.com/docs)
- **Source Code Repository:** [https://github.com/chefanshid-web/fexr-io](https://github.com/chefanshid-web/fexr-io) (`main` branch)

---

## 3. Technical Stack

| Tier | Technologies | Role / Specifications |
| :--- | :--- | :--- |
| **Backend** | Python 3.11, FastAPI (async), Uvicorn, Pydantic v2 | High-throughput asynchronous REST API, lifespan workers, CORS middleware |
| **ORM & Migrations** | SQLAlchemy 2.0 (Declarative), Alembic | Fully typed models, connection pooling, PostgreSQL dialect normalization |
| **Database** | Neon (Serverless PostgreSQL 16) | High-availability pooled database (`postgresql+psycopg2://...`), row-level locking |
| **Frontend** | Next.js 14 (App Router), React 18, TypeScript, Tailwind CSS | Responsive mobile/desktop SPA, bilingual English/Arabic layout support |
| **AI Engine** | Google Gemini API (`google-genai` SDK) | `gemini-2.5-flash` (fast extraction & CV parsing), `gemini-2.5-pro` (asset synthesis & simulation) |
| **Caching & State** | Upstash Redis (TLS) / In-Memory Single-Node Tracker | Fast rate limiting, session caching, sliding window tracking |
| **Authentication** | HS256 JWT + Refresh Tokens + Google OAuth 2.0 | Short-lived access tokens (60 min), DB-backed refresh tokens (7 days) with rotation |
| **Payments** | Stripe (Global) & Tap Payments (GCC Mada/KNET/Benefit) | Dual payment gateways with idempotent webhook validation |
| **Email Delivery** | Resend API | Transactional OTP codes and application package exports |
| **Infrastructure** | Vercel (Frontend Edge CDN) & Render (Docker Backend) | Zero-cold-start pipeline with scheduled GitHub Actions keep-alive |

---

## 4. The 5-Bot Pipeline

The core intelligence layer operates as a coordinated 5-Bot pipeline:

```mermaid
flowchart LR
    A["Bot 2: Questionnaire<br>(Intake & Vision Parser)"] --> B["Bot 3: Matcher<br>(Fit & Skill Gap Analysis)"]
    B --> C["Bot 4: Prep Engine<br>(Concurrent Asset Synthesis)"]
    C --> D["Bot 1: Head Bot<br>(Orchestrator & Delivery)"]
    C --> E["Bot 5: Outreach Sniper<br>(Hiring Manager Contact)"]
```

### **Bot 1: Head Bot (Orchestrator)**
- **Role:** Central pipeline coordinator and dispatch controller.
- **Workflow:** Monitored via `services/pipeline_service.py`. When Bot 4 finishes asset generation, Bot 1 evaluates the candidate's `NotificationPreferences`. If enabled, it triggers `email_service.send_package_email` to deliver formatted assets to the verified email and creates an immutable audit trail in `email_delivery_logs`.

### **Bot 2: Questionnaire Bot (Intake)**
- **Role:** Candidate data ingestion and resume structuring.
- **Workflow:** Ingests PDF/DOCX resumes via `POST /api/v1/intake/parse-cv` using Gemini Vision / Multimodal analysis. Extracts technical skills, soft skills, structured work history, and education. Supports "Career Pivot" targeting (`target_job_title`, `target_industry`, `target_company_type`, `target_countries`).

### **Bot 3: Matcher Bot (Analysis)**
- **Role:** Deep JD alignment and gap detection.
- **Workflow:** Compares the target JD text against the structured profile. Deducts 1 Vacancy Credit. Computes:
  1. **Fit Score (0–100%)**: Objective match index.
  2. **Matched Skills**: Hard and soft skills directly verified.
  3. **Missing Skills**: Crucial qualifications missing from the profile.
  4. **Transferable Skills**: Related competencies inferred from education/history that bridge domain pivots.
  5. **Predicted Assessments**: Identifies likely technical screeners (e.g., HireVue video analysis, HackerRank coding, SHL aptitude).

### **Bot 4: Prep Bot (Concurrent Generation Engine)**
- **Role:** Multi-asset synthesis via concurrent LLM execution.
- **Workflow:** Uses a Python `ThreadPoolExecutor` to issue 4 simultaneous Gemini prompts in parallel (~4 seconds total runtime):
  - **Asset 1 (ATS CV)**: Rewrites work experience bullets utilizing the Google XYZ formula: *"Accomplished [X] as measured by [Y] by doing [Z]"*, infusing exact JD keywords without hallucination.
  - **Asset 2 (Cover Letter)**: 250-word targeted narrative structured via the STAR framework (Situation, Task, Action, Result).
  - **Asset 3 (Interview Prep Pack)**: Top 5 predicted behavioral and technical interview questions, complete with tailored STAR answer blueprints.
  - **Asset 4 (Company Brief)**: Strategic company intelligence, recent GCC expansion initiatives, culture flags, and 2 high-impact reverse interview questions.

### **Bot 5: Outreach Bot (The GCC Sniper)**
- **Role:** Targeted Line Manager discovery and multi-channel outreach.
- **Workflow:** Queries Apollo and Hunter APIs to identify department heads and hiring managers. Drafts 3 tailored pitches:
  1. **WhatsApp Pitch (<50 words)**: High-impact, respectful GCC message with direct `wa.me` deep link.
  2. **LinkedIn InMail (<100 words)**: Value-first message highlighting measurable results.
  3. **Executive Email (<150 words)**: Formatted executive note with pre-encoded `mailto:` deep link.
  - **Compliance Guarantee:** Never sends autonomously. The candidate reviews and triggers sends through their personal accounts.

---

## 5. The Dual-Wallet AED Pricing System

Fexr.io enforces an atomic dual-credit wallet architecture tailored to the GCC market with local UAE Dirham (AED) billing:

```mermaid
flowchart TD
    User["Candidate Account"] --> VW["Vacancy Wallet<br>(AI Analysis & Preparation)"]
    User --> CW["Contact Wallet<br>(Line Manager Unlocks)"]
    VW --> RunAnalysis["Analyze Match & Generate Assets<br>(1 Vacancy Credit)"]
    CW --> UnlockManager["Unlock Line Manager Info<br>(1 Contact Credit = 5 AED)"]
```

### Credit Breakdown & Pricing Tiers

| Tier Name | Price (AED) | Vacancy Credits | Contact Credits | Bonus / Features |
| :--- | :--- | :--- | :--- | :--- |
| **Single Run** | 10 AED | 1 | 0 | Pay-as-you-go single application preparation |
| **Starter Pack** | 25 AED | 5 | 0 | 5 AED per complete application package |
| **Pro Co-Pilot** | 49 AED | 10 | 10 Free Contacts | Save 50 AED; ideal for active interview hunting |
| **Unlimited Monthly** | 99 AED / mo | **Unlimited** | 20 / month bonus | Full continuous AI generations + recurring contact unlocks |
| **Single Contact Unlock**| 5 AED | 0 | 1 | Unlock direct Line Manager email, LinkedIn & WhatsApp draft |

### Ledger Implementation Rules
- **Atomic Balance Updates:** Every deduction or credit grant is governed by PostgreSQL row locking (`SELECT ... FOR UPDATE`) in `services/credit_service.py`.
- **Audit Ledger:** Every transaction writes an immutable row to `credit_ledger` (`wallet_type`: `"vacancy"` or `"contact"`, `amount`, `balance_after`, `reason`, `reference_id`).
- **Subscription Override:** Active Pro subscribers bypass vacancy credit deduction during analysis, while contact unlocks remain strictly metered against `contact_credits`.

---

## 6. Database Schema (Neon PostgreSQL)

### Complete Table Registry

```mermaid
erDiagram
    users ||--o| profiles : has
    users ||--o{ job_applications : creates
    users ||--o{ credit_ledger : records
    users ||--o{ payment_transactions : transacts
    users ||--o{ refresh_tokens : owns
    users ||--o{ otp_codes : receives
    job_applications ||--o{ prepared_assets : contains
    job_applications ||--o| job_postings : references
    job_applications ||--o{ support_tickets : references
```

1. **`users`**:
   - `id` (UUID PK), `email` (String UNIQUE INDEX), `hashed_password` (String nullable), `auth_provider` (String default `'email'`), `google_subject` (String UNIQUE nullable), `email_verified` (Boolean), `is_superuser` (Boolean), `credits` (Integer legacy mapped), `vacancy_credits` (Integer default 1), `contact_credits` (Integer default 0), `subscription_tier` (Enum: `FREE`, `STARTER`, `PRO_MONTHLY`), `subscription_expires_at` (DateTime), `is_active` (Boolean default True), `created_at`, `updated_at`.
2. **`profiles`**:
   - `id` (UUID PK), `user_id` (UUID FK -> users.id CASCADE UNIQUE), `first_name`, `last_name`, `phone`, `current_location`, `linkedin_url`, `portfolio_url`, `target_countries` (JSONB), `target_country`, `target_job_title`, `target_industry`, `target_company_type`, `visa_status`, `notice_period_days`, `is_fresher`, `skills` (JSONB), `transferable_skills` (JSONB), `experience` (JSONB), `education` (JSONB), `completion_percentage`.
3. **`job_applications`**:
   - `id` (UUID PK), `user_id` (UUID FK), `job_posting_id` (UUID FK), `status` (Enum: `ANALYZING`, `MATCHED`, `PREPARING`, `PACKAGE_READY`, `OUTREACH_SENT`, `FAILED`), `fit_score` (Float), `matched_skills` (JSONB), `missing_skills` (JSONB), `predicted_assessments` (JSONB), `line_manager_info` (JSONB), `has_unlocked_manager` (Boolean), `outreach_sent_at` (DateTime nullable), `created_at`.
4. **`job_postings`**:
   - `id` (UUID PK), `user_id` (UUID FK), `job_title`, `company_name`, `source_url`, `description_text`, `created_at`.
5. **`prepared_assets`**:
   - `id` (UUID PK), `application_id` (UUID FK -> job_applications.id CASCADE), `asset_type` (Enum: `CV`, `COVER_LETTER`, `PREP_PACK`, `BRIEF`), `version` (Integer), `is_current` (Boolean), `content_text` (Text), `content_json` (JSONB), `ats_score` (Float), `created_at`.
6. **`credit_ledger`**:
   - `id` (UUID PK), `user_id` (UUID FK), `amount` (Integer), `balance_after` (Integer), `wallet_type` (String default `'vacancy'`), `reason` (String), `reference_id` (String nullable), `created_at`.
7. **`payment_transactions`**:
   - `id` (UUID PK), `user_id` (UUID FK), `provider` (Enum: `STRIPE`, `TAP`), `amount` (Numeric(10,2)), `currency` (String default `'AED'`), `status` (Enum: `PENDING`, `COMPLETED`, `FAILED`, `REFUNDED`), `purchase_tier` (String), `vacancy_credits_granted` (Integer), `contact_credits_granted` (Integer), `provider_transaction_id`, `idempotency_key` (String UNIQUE), `created_at`.
8. **`refresh_tokens`**:
   - `id` (UUID PK), `user_id` (UUID FK -> users.id CASCADE INDEX), `token` (String(255) UNIQUE INDEX), `expires_at` (DateTime WITH TIME ZONE), `is_revoked` (Boolean default False), `created_at`.
9. **`otp_codes`**:
   - `id` (UUID PK), `email` (String INDEX), `code_hash` (String), `expires_at` (DateTime WITH TIME ZONE), `is_used` (Boolean default False), `created_at`.
10. **`community_posts`**:
    - `id` (UUID PK), `user_id` (UUID FK), `title`, `company`, `description` (Text), `location`, `created_at`.
11. **`unlock_transactions`**:
    - `id` (UUID PK), `user_id` (UUID FK), `application_id` (UUID FK), `manager_name`, `manager_title`, `amount_paid` (Numeric(10,2)), `created_at`.
12. **`support_tickets`**:
    - `id` (UUID PK), `user_id` (UUID FK), `application_id` (UUID FK nullable), `unlock_transaction_id` (UUID FK nullable), `subject`, `message` (Text), `status` (default `'open'`), `admin_notes` (Text nullable), `created_at`.
13. **`notification_preferences`**:
    - `id` (UUID PK), `user_id` (UUID FK UNIQUE), `generation_complete_email` (Boolean), `product_updates_email` (Boolean), `gcc_market_alerts` (Boolean).
14. **`email_delivery_logs`**:
    - `id` (UUID PK), `user_id` (UUID FK), `application_id` (UUID FK nullable), `recipient_email`, `status` (default `'sent'`), `provider_message_id`, `attempt_count`, `last_error`, `created_at`.

---

## 7. The Frontend Routes (Next.js 14 App Router)

| Route Path | Access | Features & Components |
| :--- | :--- | :--- |
| **`/`** | Public | High-conversion landing page with value prop, pricing table, and feature highlights |
| **`/login`** | Public (Guest) | Bilingual (EN/AR) auth card, real Google OAuth button, 6-digit Email OTP verification, Password login |
| **`/onboarding`** | Protected | 3-step intake: drag-and-drop CV parse (Gemini Vision), target GCC country/role positioning, review |
| **`/dashboard`** | Protected | Dual-credit counter pills, JD match submission, live pipeline cards, detail modal, outreach launcher |
| **`/admin`** | Admin Only | God Mode user search, manual credit grants (+100 credits), admin role toggle, dispute refund resolution |
| **`/settings`** | Protected | Verified email badges, notification preference switches, account deletion dialog |
| **`/simulator`** | Protected | AI interview prep hub with past simulation history and practice launch controls |
| **`/simulator/chat/[id]`** | Protected | Real-time interactive AI mock interview session with simulated GCC hiring manager persona |
| **`/simulator/results/[id]`**| Protected | Comprehensive interview scorecard, communication evaluation, STAR breakdown, improvement points |
| **`/community`** | Protected | Peer-to-peer GCC job sharing board and referral network |
| **`/_not-found`** | Public | Custom 404 handler with quick navigation back to `/dashboard` |
| **`/icon.png` / `/icon.svg`**| Public | Dynamic SVG-based brand favicon with geometric forward checkmark / F |

---

## 8. Security & Compliance Rules (The Non-Negotiables)

1. **Zero Credential Custody:** Fexr.io never solicits, stores, or proxies user passwords for third-party platforms (LinkedIn, Gmail, Indeed).
2. **Zero Automated Scraping:** The system never crawls third-party job boards. Job descriptions are explicitly provided by the user.
3. **No Auto-Submission:** All job submissions and outreach messages are triggered manually by the candidate via deep links (`wa.me`, `mailto:`) or direct employer portals.
4. **Strict Output Grounding (Anti-Hallucination):** Gemini prompts enforce strict RAG grounding. The system will infer transferable skills based on actual achievements, but will never invent fake degrees, employers, or metrics.
5. **Atomic Ledger Integrity:** All credit transactions run inside transactions with `SELECT ... FOR UPDATE` row-level locks.
6. **Dual-Token Authentication Security:**
   - Access tokens expire strictly in **60 minutes**.
   - Refresh tokens expire in **7 days**, are stored hashed/opaque in PostgreSQL, and rotate upon every refresh call. Old tokens are immediately revoked to prevent token replay attacks.
   - Calling `/auth/logout` explicitly marks refresh tokens as revoked in the database.
7. **Rate Limiting Guardrails:**
   - `/auth/request-otp` enforces a **60-second cooldown** and a **max 5 requests per 15 minutes** quota per email, alongside a **max 10 requests per minute** per IP address.
8. **Idempotent Webhooks:** Webhook handlers (Stripe and Tap) check uniqueness against `payment_transactions.idempotency_key` before modifying balances.
9. **CORS Protocol:** Restricted to authorized production domains (`https://frontend-opal-tau-20.vercel.app`) and local development origins, with explicit method whitelisting and guaranteed error CORS headers.

---

## 9. Current Project Status

- [x] **Backend Core & Tests:** 47/47 passing tests across auth, bots, credits, pipelines, and webhooks.
- [x] **Frontend UI Compilation:** 14/14 Next.js production routes building cleanly with 0 TypeScript/ESLint errors.
- [x] **Google OAuth 2.0:** Live production integration with official Google Client ID (`153475735203-kl0l0akj5c6t8hadq3ic17ic54kk7enc.apps.googleusercontent.com`).
- [x] **Vercel & Render Deployment:** Production instances deployed with SSL, custom routing, and unified CORS.
- [x] **Neon PostgreSQL Database:** Schema migrated with pooled connection string normalization (`postgresql+psycopg2://`).
- [x] **Dual-Wallet Pricing:** Implemented with localized AED pricing (10 AED single, 25 AED starter, 49 AED pro, 99 AED unlimited, 5 AED contact unlock).
- [x] **JWT Token Hardening:** Short-lived 60-minute access tokens and 7-day database-backed refresh tokens with rotation and revocation on logout.
- [x] **OTP Rate Limiting:** Multi-tiered rate limiter on `/auth/request-otp` with per-email cooldown and per-IP sliding window.
- [x] **Custom SVG Logo:** Scalable vector logo with blue-to-emerald gradient (`#2563eb` -> `#10b981`) deployed across Navbar, Login, and browser favicon.
- [x] **GitHub Actions Keep-Alive:** Automated 10-minute cron workflow keeping the Render free backend awake without cold starts.

---

## 10. Deployment & Environment Variables

### Backend Environment Variables (Render)
Configure these in the Render Dashboard (`fexr-api` Service) or via `render.yaml`:

```ini
# Environment & Server
PORT=10000
ENVIRONMENT=production
PROJECT_NAME=FLEXIR.AI API
API_URL=https://fexr-io.onrender.com
FRONTEND_URL=https://frontend-opal-tau-20.vercel.app

# Database & Cache
DATABASE_URL=postgresql+psycopg2://[USER]:[PASSWORD]@[NEON_HOST]/fexr_db?sslmode=require
REDIS_URL=rediss://default:[PASSWORD]@[UPSTASH_HOST]:6379

# Cryptography & Authentication
SECRET_KEY=[CRYPTOGRAPHICALLY_SECURE_RANDOM_SECRET_KEY]
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
REFRESH_TOKEN_EXPIRE_DAYS=7
GOOGLE_CLIENT_ID=153475735203-kl0l0akj5c6t8hadq3ic17ic54kk7enc.apps.googleusercontent.com

# AI Models
GEMINI_API_KEY=AIzaSy...

# Email Delivery
RESEND_API_KEY=re_...

# Payments
STRIPE_SECRET_KEY=sk_live_...
STRIPE_WEBHOOK_SECRET=whsec_...
TAP_API_KEY=sk_live_...
TAP_WEBHOOK_SECRET=...

# Intelligence APIs
APOLLO_API_KEY=...
HUNTER_API_KEY=...
```

### Frontend Environment Variables (Vercel)
Configure via the Vercel CLI or Dashboard:

```ini
NEXT_PUBLIC_API_URL=https://fexr-io.onrender.com/api/v1
NEXT_PUBLIC_GOOGLE_CLIENT_ID=153475735203-kl0l0akj5c6t8hadq3ic17ic54kk7enc.apps.googleusercontent.com
```

### Essential CLI Operations

```bash
# 1. Trigger Backend Production Redeploy
git add .
git commit -m "feat/fix: descriptive message"
git push origin main
# (Render automatically detects git push and triggers build)

# 2. Trigger Frontend Production Redeploy
cd frontend
vercel --prod -y

# 3. Add Frontend Environment Variable via CLI
vercel env add NEXT_PUBLIC_GOOGLE_CLIENT_ID production

# 4. Verify Local Next.js Build
cd frontend
npm run build

# 5. Run Backend Pytest Suite
docker exec fexr_api pytest -v
```

---

## 11. How to Command Antigravity in the Future

When opening a new chat or delegating to an agent, paste the following prompt template:

```markdown
Here is the `FEXR_MASTER_BLUEPRINT.md` single source of truth for the Fexr.io project.

I need you to work on the following objective:
[DESCRIBE YOUR TASK OR DESIRED FEATURE HERE]

Before taking any action:
1. Review the architecture, data models, and live production endpoints in `FEXR_MASTER_BLUEPRINT.md`.
2. Adhere strictly to the Security & Compliance rules (no auto-submission, zero credential custody, atomic dual-credit ledger).
3. If modifying the backend, run syntax checks and verify live health endpoints.
4. If modifying the frontend, run `npm run build` inside `frontend/` to ensure 0 TypeScript errors before deploying with `vercel --prod`.
5. Update Section 9 (Project Status Log) in `FEXR_MASTER_BLUEPRINT.md` once complete.
```
