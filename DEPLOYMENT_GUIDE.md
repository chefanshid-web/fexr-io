# √ FLEXIR.AI — Zero-Cost Production Deployment Guide

This guide details how to deploy **FLEXIR.AI** into a high-availability production environment **for \$0/month** using enterprise-grade serverless free tiers:

| Component | Platform | Free Tier Benefits |
| :--- | :--- | :--- |
| **Database** | [Neon](https://neon.tech) (PostgreSQL 16) | 0.5 GB storage, pooled serverless compute, auto-branching |
| **Backend API** | [Render](https://render.com) (Docker) | Free Web Service with Docker runtime & custom domains |
| **Frontend UI** | [Vercel](https://vercel.com) (Next.js 14) | Global Edge CDN, automated SSL, unlimited preview deployments |
| **Distributed Cache** | [Upstash](https://upstash.com) (Redis 7) | 10,000 commands/day, zero-maintenance REST & TLS Redis |
| **Email Delivery** | [Resend](https://resend.com) | 3,000 emails/month, 100 emails/day, verified DKIM/SPF domain |
| **Availability Keeper** | [UptimeRobot](https://uptimerobot.com) | 50 free HTTP monitors, 5-minute health check interval |

---

## Architecture Flow

```mermaid
flowchart TD
    User([Job Seeker Browser]) -->|HTTPS / Next.js| Vercel[Vercel Global CDN: fexr.io]
    Vercel -->|REST API v1 Requests| Render[Render Web Service: fexr-api.onrender.com]
    UptimeRobot[UptimeRobot Monitor] -->|Every 5 mins to /health| Render
    
    subgraph Render Managed Docker
        Render -->|Connection Pooling| Neon[(Neon PostgreSQL 16)]
        Render -->|Atomic Tokens & Rate Limits| Upstash[(Upstash Redis 7)]
        Render -->|CV Parsing & Bot Pipeline| Gemini[Google Gemini 2.5 Flash / Pro]
        Render -->|Email Packages & OTP| Resend[Resend API: mail.fexr.io]
        Render -->|Line Manager Hunting| Apollo[Apollo.io & Hunter.io APIs]
    end
```

---

## Step 1: Neon PostgreSQL Setup

1. **Create an Account:** Sign up at [neon.tech](https://neon.tech).
2. **Create a Project:**
   - Name: `fexr-production`
   - Postgres Version: `16`
   - Region: Select the region closest to your target market (e.g., `AWS eu-central-1 Frankfurt` or `AWS us-east-1 N. Virginia`).
3. **Obtain the Connection String:**
   - In the Neon Console Dashboard, navigate to **Connection Details**.
   - Ensure the **Connection Pooling** checkbox is **checked** (`-pooler` hostname).
   - Neon provides a string formatted as:
     ```text
     postgresql://alex:AbC123dEf@ep-cool-fog-123456-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require
     ```
   - *Note:* Fexr.io's `config.py` automatically normalizes `postgresql://` and `postgres://` to `postgresql+psycopg2://`. You can copy this URI directly.

---

## Step 2: Upstash Redis Setup

1. **Create an Account:** Sign up at [upstash.com](https://upstash.com).
2. **Create a Database:**
   - Name: `fexr-redis-cache`
   - Type: `Regional`
   - Region: Match your Neon database region (e.g., Frankfurt or N. Virginia).
   - Eviction: `No eviction` or `allkeys-lru`.
3. **Copy the Redis URI:**
   - In the database view under the **Details** tab, scroll to **Connect your database**.
   - Select the **redis-py** or **ioredis** tab, or copy the direct TLS URL:
     ```text
     rediss://default:YOUR_UPSTASH_PASSWORD@YOUR_ENDPOINT.upstash.io:6379
     ```
   - *Important:* Ensure the protocol starts with `rediss://` (secure TLS).

---

## Step 3: Resend Email Setup

1. **Create an Account:** Sign up at [resend.com](https://resend.com).
2. **Generate API Key:**
   - Go to **API Keys** ➔ **Create API Key**.
   - Name: `Fexr Production`.
   - Permissions: `Full Access`.
   - Copy the key starting with `re_...`.
3. **Verify Your Domain:**
   - Go to **Domains** ➔ **Add Domain** (e.g. `mail.fexr.io` or `fexr.io`).
   - Add the generated **DKIM**, **SPF (TXT)**, and **MX** records in your DNS provider (Cloudflare, Namecheap, GoDaddy).
   - Once verified, you can send emails from `applications@fexr.io`.
   - *(Optional for rapid testing)*: If you do not have a domain ready yet, Resend allows testing from `onboarding@resend.dev` sending exclusively to your verified account registration email.

---

## Step 4: Render Docker Backend Deployment

We have configured `render.yaml` in the project root to automatically orchestrate the Docker container build and health checks.

1. **Sign Up & Connect GitHub:**
   - Go to [render.com](https://render.com).
   - Connect your GitHub / GitLab account where the `fexr-io` repository is pushed.
2. **Deploy via Blueprint:**
   - Click **New +** ➔ **Blueprint**.
   - Select your `fexr-io` repository.
   - Render will parse `render.yaml` and configure the `fexr-api` web service.
3. **Configure Environment Variables in Render Dashboard:**
   Under **Environment**, populate the sensitive keys:

| Key | Value | Description |
| :--- | :--- | :--- |
| `DATABASE_URL` | `postgresql+psycopg2://...` | Neon pooled connection string |
| `REDIS_URL` | `rediss://...` | Upstash TLS Redis connection string |
| `GEMINI_API_KEY` | `AIzaSy...` | Google AI Studio API Key |
| `GOOGLE_CLIENT_ID` | `...apps.googleusercontent.com` | Google Cloud OAuth 2.0 Web Client ID |
| `RESEND_API_KEY` | `re_...` | Resend API key |
| `STRIPE_SECRET_KEY` | `sk_live_...` | Stripe Production Secret Key |
| `STRIPE_WEBHOOK_SECRET` | `whsec_...` | Stripe Webhook Secret |
| `TAP_API_KEY` | `sk_live_...` | Tap Payments API Secret Key |
| `TAP_WEBHOOK_SECRET` | `...` | Tap Payments Webhook Secret |
| `APOLLO_API_KEY` | `...` | Apollo.io API Key (Line Manager Hunting) |
| `HUNTER_API_KEY` | `...` | Hunter.io API Key (Email verification) |
| `API_URL` | `https://fexr-api.onrender.com` | Your Render public service URL |
| `FRONTEND_URL` | `https://fexr.io` | Your Vercel frontend URL |

4. **Trigger Deployment:**
   - Click **Apply Blueprint** or **Manual Deploy** ➔ **Deploy latest commit**.
   - Render will build the Docker container using Python 3.11, expose dynamic `$PORT`, and run the health check against `/health`.

---

## Step 5: Database Migration (Alembic to Neon)

Once your Neon database is created and before running the live app, apply all 10 Alembic migrations to create the database schema:

### Method A: From Your Local Terminal (Recommended)
Run PowerShell from the project root:

```powershell
$env:DATABASE_URL="postgresql+psycopg2://user:password@ep-xyz-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require"
alembic upgrade head
```

Verify migration status:
```powershell
alembic current
# Output: e1a7b4c8d9e0 (head)
```

### Method B: From the Render Web Shell
1. Go to the Render dashboard ➔ **fexr-api** ➔ **Shell**.
2. Run:
   ```bash
   alembic upgrade head
   alembic current
   ```

---

## Step 6: Vercel Frontend Deployment

1. **Sign in to Vercel:** Go to [vercel.com](https://vercel.com) and log in.
2. **Import Repository:**
   - Click **Add New...** ➔ **Project**.
   - Select your repository.
3. **Configure Build Settings:**
   - **Root Directory:** Click **Edit** and choose `frontend`.
   - **Framework Preset:** `Next.js` (detected automatically).
   - **Build Command:** `next build`
   - **Output Directory:** `.next`
4. **Set Environment Variables:**

| Name | Example Value | Description |
| :--- | :--- | :--- |
| `NEXT_PUBLIC_API_URL` | `https://fexr-api.onrender.com/api/v1` | Render backend URL (**must end with `/api/v1`**) |
| `NEXT_PUBLIC_GOOGLE_CLIENT_ID` | `...apps.googleusercontent.com` | Google Cloud OAuth Client ID |

5. **Deploy:** Click **Deploy**. Vercel will run `npm run build` and provision your application on global edge servers.

---

## Step 7: The "Keep-Awake" Monitor (Zero Cold Starts)

> [!NOTE]
> Render's free tier web services automatically spin down (sleep) after 15 minutes of inactivity. When a user visits the app after it sleeps, they may experience a 30–50 second cold-start delay.
> Setting up a free Uptime monitor pings `/health` every 5 minutes, preventing the container from sleeping.

1. **Create an Account:** Sign up at [uptimerobot.com](https://uptimerobot.com).
2. **Add New Monitor:**
   - Click **+ Add New Monitor**.
   - **Monitor Type:** `HTTP(s)`
   - **Friendly Name:** `FLEXIR.AI API Health Monitor`
   - **URL (or IP):** `https://fexr-io.onrender.com/health`
   - **Monitoring Interval:** `Every 5 minutes`
3. **Save:** Click **Create Monitor**.
4. **Outcome:** UptimeRobot pings the lightweight `/health` endpoint continuously. Your Render backend stays warm 24/7 with zero subscription costs.

---

## Step 8: Payment Webhook Configuration

After both backend and frontend are deployed:

### Stripe Webhook
1. Go to [Stripe Dashboard ➔ Developers ➔ Webhooks](https://dashboard.stripe.com/webhooks).
2. Click **Add endpoint**.
3. **Endpoint URL:** `https://fexr-api.onrender.com/api/v1/payments/webhook/stripe`
4. **Events to listen to:**
   - `checkout.session.completed`
5. Reveal the **Signing secret** (`whsec_...`) and update `STRIPE_WEBHOOK_SECRET` in Render.

### Tap Payments Webhook
1. Go to [Tap Dashboard ➔ Webhooks](https://dashboard.tap.company).
2. Set webhook target URL to: `https://fexr-api.onrender.com/api/v1/payments/webhook/tap`
3. Configure event triggers for `CHARGE.CAPTURED`.

---

## Step 9: Post-Deployment Smoke Test Checklist

- [ ] **Health Check:** Open `https://fexr-io.onrender.com/health` in browser. Expect `{"status":"healthy","service":"FLEXIR.AI API","database":"connected"}`.
- [ ] **Interactive Swagger:** Open `https://fexr-io.onrender.com/docs` to verify API v1 schemas.
- [ ] **Frontend Login:** Visit `https://your-app.vercel.app/login` and verify Mock / Google OAuth login redirects to `/onboarding`.
- [ ] **Dual-Wallet Balances:** Inspect navbar in `/dashboard` displaying `[🎯 Vacancies: 1]` and `[📇 Contacts: 0]`.
- [ ] **CV Upload Intake:** Upload sample CV on `/onboarding` and confirm skills and target job title extraction.
- [ ] **Outreach Sniper:** Open detail modal on `/dashboard` and test deep links for WhatsApp (`wa.me`), LinkedIn, and Email (`mailto:`).
- [ ] **Uptime Status:** Verify UptimeRobot status dashboard shows 100% green uptime.
