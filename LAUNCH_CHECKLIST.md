# √ FLEXIR.AI — 1-Click Zero-Cost Launch Checklist

Follow these 5 steps in order. Every single service used here is **100% free forever** (no credit card required on Neon, Upstash, or UptimeRobot).

---

## Step 1: Create Your Free Database (Neon PostgreSQL)

1. Open **[https://console.neon.tech/signup](https://console.neon.tech/signup)** and sign up with your GitHub or Google account.
2. On the welcome screen, click the **"Create Project"** button.
3. In the project form:
   - **Project Name:** Type `fexr-production`
   - **Postgres version:** Leave as `16`
   - **Region:** Select `Frankfurt (eu-central-1)` or `AWS US East (N. Virginia)`
4. Click the **"Create Project"** button at the bottom.
5. In the **Connection Details** popup modal:
   - Check the box that says **"Connection pooling"** (crucial for serverless FastAPI).
   - In the dropdown above the code box, select **"Postgres"** or **"Connection string"**.
   - Copy the string that looks like this:
     ```text
     postgresql://alex:AbC123dEf@ep-cool-fog-123456-pooler.eu-central-1.aws.neon.tech/neondb?sslmode=require
     ```
   - Save this string. This is your `DATABASE_URL`.

---

## Step 2: Create Your Free Cache (Upstash Redis)

1. Open **[https://console.upstash.com/login](https://console.upstash.com/login)** and sign in with GitHub or Google.
2. Click the **"Create Database"** button (top right or center).
3. In the database setup:
   - **Name:** Type `fexr-cache`
   - **Type:** Select **Regional**
   - **Region:** Choose the same region as Neon (e.g. `eu-central-1` or `us-east-1`).
   - **TLS (SSL):** Keep enabled.
4. Click **"Create"**.
5. On the database dashboard, scroll down to the **"Connect your database"** section:
   - Click the **"redis-cli"** or **"ioredis"** tab to view the URI.
   - Copy the URL that starts with `rediss://`:
     ```text
     rediss://default:AbCdEf1234567890@fexr-cache-12345.upstash.io:6379
     ```
   - Save this string. This is your `REDIS_URL`.

---

## Step 3: Deploy the Backend (Render)

1. Open **[https://dashboard.render.com](https://dashboard.render.com)** and sign in with your GitHub account.
2. Click the blue **"New +"** button in the top navbar and click **"Blueprint"**.
3. Under **"Connect a repository"**, select your newly pushed `fexr-io` GitHub repo.
4. Render will detect the `render.yaml` file in the root and display the service name **`fexr-api`**.
5. Click **"Apply"** or click on the service to review its environment variables:
   - Fill in `DATABASE_URL` with your Neon string from Step 1.
   - Fill in `REDIS_URL` with your Upstash string from Step 2.
   - Fill in `GEMINI_API_KEY` with your key from [Google AI Studio](https://aistudio.google.com/app/apikey).
   - Fill in other optional keys (`GOOGLE_CLIENT_ID`, `RESEND_API_KEY`, `STRIPE_SECRET_KEY`) from `.env.production.example`.
6. Click **"Save Changes"** and click **"Manual Deploy"** ➔ **"Deploy latest commit"**.
7. Wait 2–3 minutes for the build to finish. Once you see **"Live"** with a green dot:
   - Copy your Render backend URL (e.g., `https://fexr-api.onrender.com`).
8. **Run Database Migrations:**
   - In the Render left sidebar, click the **"Shell"** tab.
   - Click **"Connect"**.
   - Type this command and press Enter:
     ```bash
     alembic upgrade head
     ```
   - You should see `INFO [alembic.runtime.migration] Context impl PostgresqlImpl.` followed by `Running upgrade ... -> e1a7b4c8d9e0`.
   - Your Neon database tables are now created and ready.

---

## Step 4: Deploy the Frontend (Vercel)

1. Open **[https://vercel.com/new](https://vercel.com/new)** and sign in with GitHub.
2. Under **"Import Git Repository"**, find your `fexr-io` repository and click **"Import"**.
3. In the project configuration screen:
   - **Project Name:** `fexr-io` (or leave default)
   - **Framework Preset:** `Next.js` (auto-detected)
   - **Root Directory:** Click **"Edit"** next to the root folder icon, select the **`frontend`** folder, and click **"Continue"**.
4. Expand the **"Environment Variables"** dropdown and add:
   - **Key:** `NEXT_PUBLIC_API_URL`
   - **Value:** `https://fexr-api.onrender.com/api/v1` *(Replace with your actual Render URL from Step 3, ensuring it ends with `/api/v1`)*
   - *(Optional)* **Key:** `NEXT_PUBLIC_GOOGLE_CLIENT_ID`
   - *(Optional)* **Value:** Your Google OAuth Client ID.
5. Click the blue **"Deploy"** button.
6. Wait 60 seconds. When confetti appears, click **"Continue to Dashboard"** or click the screenshot to open your live application (e.g. `https://fexr-io.vercel.app`).

---

## Step 5: Keep the Backend Awake (UptimeRobot)

Render's free tier sleeps after 15 minutes of inactivity. Pinging it every 5 minutes keeps it awake permanently with **zero cold starts**.

1. Open **[https://uptimerobot.com/signUp](https://uptimerobot.com/signUp)** and sign up for free.
2. In the dashboard, click the green **"+ Add New Monitor"** button (top left).
3. Fill in the monitor settings:
   - **Monitor Type:** Select `HTTP(s)`
   - **Friendly Name:** Type `FLEXIR.AI API Health`
   - **URL (or IP):** Paste your Render URL with `/health` at the end:
     ```text
     https://fexr-io.onrender.com/health
     ```
   - **Monitoring Interval:** Set the slider to **`Every 5 minutes`**
4. Click the **"Create Monitor"** button at the bottom.
5. **Done!** Your backend will now stay awake 24/7/365 at zero cost.

---

## Final Verification Checklist

- [ ] Open `https://fexr-io.onrender.com/health` in your browser. It should say:
  `{"status":"healthy","service":"FLEXIR.AI API","database":"connected"}`
- [ ] Open your Vercel URL `https://your-frontend.vercel.app/login`.
- [ ] Click **"Sign In with Google"** or use the **"Dev Mock Login"** to log in.
- [ ] You are redirected to `/onboarding` and `/dashboard` with 1 free Vacancy Credit active!
