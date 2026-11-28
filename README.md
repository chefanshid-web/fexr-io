# √ FLEXIR.AI — Assessment-First Career Co-Pilot

A legally compliant, AI-powered job application co-pilot for GCC job seekers. FLEXIR.AI prepares tailored CVs, cover letters, assessment practice packs, and company briefs — but **never** scrapes job boards, stores platform credentials, or auto-submits applications. The user stays in control.

---

## 🎯 What It Does

For each job the user pastes:
1. **Bot 3 (Matcher)** — Computes fit score, matched skills, missing gaps, and predicts assessment types (HireVue, HackerRank, SHL, etc.).
2. **Bot 4 (Prep)** — Concurrently generates:
   - ATS-optimized CV (with verified ATS keyword match score)
   - Tailored 250-word STAR cover letter
   - Assessment prep pack (practice questions + STAR frameworks)
   - Company & role intelligence brief
3. **Bot 1 (Head)** — Emails the user the package with a direct link to the original job posting.
4. **Bot 2 (Questionnaire)** — Structured intake that normalizes the candidate's background into clean JSONB.

The user clicks "Apply" on the employer's site themselves, using the prepared assets. **No bots log into LinkedIn. No credentials are stored. No assessments are solved.**

---

## 🏗 Architecture & 4-Bot Pipeline Flow

```mermaid
flowchart TD
    Candidate([Candidate / User]) -->|1. Structured Answers| Bot2[Bot 2: Questionnaire Bot]
    Bot2 -->|Gemini Normalization| DB_Profile[(PostgreSQL: Profile JSONB)]
    
    Candidate -->|2. Pastes Job Title & JD Text| API_Analyze[/POST /api/v1/applications/analyze/]
    API_Analyze -->|Row-locked Credit Check| Ledger[Atomic Credit Ledger]
    Ledger -->|Credit Deducted / Sub Checked| Bot3[Bot 3: Matcher Bot]
    
    DB_Profile -.->|Read Skills & Exp| Bot3
    Bot3 -->|Computes Fit Score, Gaps & Tests| AppRecord[(Job Application: MATCHED)]
    AppRecord -->|Returns Fit Score to UI| Candidate
    
    Candidate -->|3. Clicks 'Generate Package'| API_Prepare[/POST /api/v1/applications/:id/prepare/]
    API_Prepare -->|HTTP 202 Accepted| BG_Worker[[FastAPI BackgroundTasks]]
    
    subgraph Concurrent Bot 4 Execution
        BG_Worker --> Bot4[Bot 4: Prep Bot - Gemini 1.5 Pro]
        Bot4 --> GenCV[ATS-Optimized CV & Score]
        Bot4 --> GenCL[250-Word STAR Cover Letter]
        Bot4 --> GenPack[STAR Assessment Prep Pack]
        Bot4 --> GenBrief[Company & Role Intel Brief]
    end
    
    GenCV & GenCL & GenPack & GenBrief --> AssetStore[(Prepared Assets Table)]
    AssetStore --> Bot1[Bot 1: Head Bot / Orchestrator]
    Bot1 -->|Dispatches Notification & Direct Link| EmailNotification([User Inbox / Dashboard Ready])
```

---

## 🤖 The 4-Bot Suite

| Bot | Name | Role | Model / Tech | Output |
| :--- | :--- | :--- | :--- | :--- |
| **Bot 1** | **Head Bot** | Master Pipeline Orchestrator | Python / Event Loop | Coordinates multi-bot lifecycle, validates asset completeness, emails direct job links. |
| **Bot 2** | **Questionnaire Bot** | Candidate Data Ingestion | `gemini-1.5-flash` | Normalizes messy work histories, handles fresh graduate branching, scores profile readiness (0–100%). |
| **Bot 3** | **Matcher Bot** | Evaluation & Assessment Predictor | `gemini-1.5-flash` | Fit score (0–100%), matched keywords, skill gaps, and assessment prediction (HireVue, SHL, HackerRank). |
| **Bot 4** | **Prep Bot** | Multi-Asset Generation Engine | `gemini-1.5-pro` | Concurrent generation of ATS CV, 250-word STAR cover letter, practice question pack, and company brief. |

---

## 💳 Credit Ledger & Multi-Gateway Monetization

FLEXIR.AI implements an institutional double-entry credit ledger protected by PostgreSQL row locking:

- **Upfront Deduction with Rollback Protection**: Credits are reserved using `SELECT ... FOR UPDATE` before expensive Gemini generation. If an AI call fails, the credit is automatically refunded to the user's ledger.
- **Concurrency & Replay Defense**: Prevents multi-tab race conditions where candidates fire simultaneous requests on 1 credit.
- **Dual Payment Gateways**:
  - **Stripe**: Global card checkout with webhook HMAC-SHA256 signature verification (`stripe-signature`).
  - **Tap Payments**: GCC localized checkout supporting **Mada (Saudi Arabia)**, **KNET (Kuwait)**, **Benefit (Bahrain)**, and **Apple Pay**.
- **Payment Idempotency**: Repeated webhook deliveries from payment networks update state without double-granting credits.

---

## 🛠 Tech Stack

### Backend
- **Framework**: FastAPI (Python 3.11)
- **Database & ORM**: PostgreSQL 16 + SQLAlchemy 2.0 (Declarative JSONB mapping)
- **Database Migrations**: Alembic 1.13+
- **Caching & Broker**: Redis 7 Alpine
- **AI Engine**: Google Generative AI (`gemini-1.5-flash` for extraction, `gemini-1.5-pro` for synthesis)
- **Authentication**: PyJWT (HS256) + Passlib/Bcrypt (pinned to `bcrypt==4.0.1`)
- **Payments**: Stripe SDK + Tap Payments REST API

### Frontend
- **Framework**: Next.js 14/15 (App Router, Client Components with `<Suspense>`)
- **Language & Styles**: TypeScript 5 + Tailwind CSS
- **Networking**: Custom Type-safe API Client with auto token hydration and 401 interceptors

---

## 📡 REST API Reference

### Authentication
- `POST /api/v1/auth/register` — Registers account, grants 1 signup bonus credit, creates audit ledger record.
- `POST /api/v1/auth/login` — Form-data login (OAuth2 / Swagger UI compatible).
- `POST /api/v1/auth/login/json` — JSON body login for SPA frontends.
- `GET  /api/v1/auth/me` — Returns user profile, remaining credits, and active subscription status.

### Intake (Bot 2)
- `GET  /api/v1/intake/questions` — Dynamic questionnaire questions with fresher branching.
- `POST /api/v1/intake/submit` — Ingests candidate answers, runs LLM normalization into JSONB.
- `GET  /api/v1/intake/profile` — Retrieves structured candidate profile.

### Application Pipeline (Bot 3 & Bot 4)
- `POST /api/v1/applications/analyze` — **Bot 3**: Deducts 1 credit upfront, computes fit score and predicts tests.
- `POST /api/v1/applications/{id}/prepare` — **Bot 4**: Dispatches background multi-asset generator (HTTP 202).
- `GET  /api/v1/applications` — Lists candidate's analyzed jobs and status.
- `GET  /api/v1/applications/{id}` — Full package view with all active generated assets.

### Payments & Webhooks
- `POST /api/v1/payments/checkout` — Generates Stripe or Tap checkout session.
- `POST /api/v1/payments/webhook/stripe` — Raw-body verified Stripe event listener.
- `POST /api/v1/payments/webhook/tap` — HMAC verified Tap Payments event listener.

---

## 🚀 Quick Start Guide

### 1. Prerequisites
- Docker & Docker Compose
- Google Gemini API Key
- Stripe & Tap Secret Keys

### 2. Launch Services with Docker Compose
```bash
# Build and run API, PostgreSQL, and Redis
docker compose up --build -d

# Check live logs
docker compose logs -f api
```

### 3. Run Database Migrations
```bash
# Apply schema to PostgreSQL
docker compose exec api alembic upgrade head
```

### 4. Run the Automated Test Suite
```bash
# Runs full test suite
docker compose exec api pytest -v
```

The FastAPI Swagger interactive documentation is live at: **`http://localhost:8000/docs`**.

