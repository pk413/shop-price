# ShopPrice Deployment & Operations Runbook

ShopPrice runs in **two free-tier environments** using the exact same Python-only FastAPI + Jinja2 + HTMX + PWA codebase:
1. **Local Development & CLI Testing**: Raspberry Pi 4 (`http://localhost:8000`, `APP_ENV=development`)
2. **Production Hosting**: Render Free Tier (`https://shop-price.onrender.com`, `APP_ENV=production`) + Supabase Free Tier + `cron-job.org` Keep-Alive

---

## 1. Environment Matrix

| Setting / Aspect | Raspberry Pi 4 (Local CLI) | Render Free Tier (Production) |
|---|---|---|
| **URL** | `http://localhost:8000` (or `http://<rpi-ip>:8000`) | `https://shop-price.onrender.com` |
| **`APP_ENV`** | `development` | `production` |
| **Session Cookie `Secure`** | `False` (HTTP localhost / LAN) | `True` (automatic Render HTTPS) |
| **Python Version** | Python 3.11+ (e.g., 3.13.5 on Debian RPi OS) | `3.11.11` (`PYTHON_VERSION` in `render.yaml`) |
| **Region & RAM** | Local RPi 4 hardware | `singapore`, 512 MB RAM |
| **Uvicorn Command** | `uvicorn app.main:app --host 0.0.0.0 --port 8000` | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --proxy-headers --forwarded-allow-ips="*"` |
| **Monthly Quota** | Unlimited local uptime | 750 free instance hours/month |
| **Filesystem** | Persistent local SD/SSD | Ephemeral disk (all state in Supabase DB & Storage) |
| **Keep-Alive** | Not required locally | `cron-job.org` 10m `/health` ping + 6h Supabase read |

---

## 2. Database Setup (Supabase Free Tier)

1. Create a free Supabase project in the closest Asia region (e.g., **Singapore `ap-southeast-1`**) to minimize latency to Render's Singapore instance.
2. Open **Supabase Dashboard → SQL Editor** and execute root `schema.sql` (completely idempotent):
   - Creates `public.categories`, `public.products`, `public.purchase_logs` (composite PK `(purchase_date, id)`).
   - Enables RLS on all 3 tables with explicit `SELECT`/`INSERT`/`UPDATE`/`DELETE` policies `TO authenticated` using `(select auth.uid()) = user_id`.
   - Creates the `product-images` Storage bucket (2 MB max, JPEG/PNG/WebP) and `storage.objects` RLS policies.
3. In **Supabase Dashboard → Project Settings → API**, copy:
   - `Project URL` → `SUPABASE_URL`
   - `anon` public key → `SUPABASE_ANON_KEY`
   - `service_role` secret key → `SUPABASE_SERVICE_ROLE_KEY` (**strictly backend-only**)

---

## 3. Local Development & Testing on Raspberry Pi 4 CLI

### 3.1 Setup
```bash
cd /home/pi/ShopPrice
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
chmod 600 .env
# Edit .env with your Supabase keys and keep APP_ENV=development
```

### 3.2 Run Local Server
```bash
source .venv/bin/activate
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
Verify locally:
```bash
curl -sS http://localhost:8000/health
```

### 3.3 Run Verification Suite on Raspberry Pi 4
```bash
# Unit & API tests (no live Supabase required)
PYTHONPATH=. .venv/bin/pytest tests/ -v --ignore=tests/e2e

# Playwright Mobile & PWA E2E tests
PYTHONPATH=. .venv/bin/pytest tests/e2e/ -v

# CodeRabbit CLI review before committing
PATH="$HOME/.local/bin:$PATH" coderabbit review --plain
```

---

## 4. Production Deployment on Render Free Tier

`render.yaml` defines the complete Render Blueprint:
- **Service Name**: `shop-price` (resolves to `https://shop-price.onrender.com`)
- **Region**: `singapore`
- **Plan**: `free` (512 MB RAM, 750 free hours/month, ephemeral disk)
- **Worker Count**: `--workers 1` (mandatory to stay safely under 512 MB RAM without OOM kills)
- **Proxy Headers**: `--proxy-headers --forwarded-allow-ips="*"` (required so FastAPI reads `X-Forwarded-Proto: https` and `X-Forwarded-For` real client IP for rate limiting and `Origin` checks)
- **Secrets**:
  - `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY` have `sync: false` and must be entered manually in the Render Dashboard Environment tab.
  - `SESSION_SECRET_KEY` and `APP_SECRET_KEY` use `generateValue: true`.

### 4.1 Deploy Steps
1. Push the authorized branch to `pk413/shop-price` (never push `.env` or auto-push without explicit user authorization).
2. In **Render Dashboard → New → Blueprint**, connect `pk413/shop-price` and select `render.yaml`.
3. Fill in `SUPABASE_URL`, `SUPABASE_ANON_KEY`, and `SUPABASE_SERVICE_ROLE_KEY`.
4. Trigger deploy and confirm Render health check passes at `GET https://shop-price.onrender.com/health`.

### 4.2 Ephemeral Disk Reminder
Render Free Tier resets local container files on every restart or deploy. Never write product images, logs, or SQLite files to local disk in production — all persistent records live in Supabase PostgreSQL and all product images upload directly to Supabase Storage (`product-images`).

---

## 5. Free-Tier Keep-Alive Architecture (`cron-job.org`, No `APScheduler`)

To stay within Render's 512 MB RAM ceiling and 750 free hours/month while keeping both Render and Supabase responsive:
- **No in-process `APScheduler`**: Removed from the target runtime architecture to save background thread overhead and RAM.
- **Render Keep-Alive (`cron-job.org`)**:
  1. Create a free account at `https://cron-job.org`.
  2. Create a cron job targeting `https://shop-price.onrender.com/health`.
  3. Method: `GET` (or `HEAD`).
  4. Schedule: Every **10 minutes** (`*/10 * * * *`) to prevent Render's 15-minute inactivity spin-down.
- **Supabase Keep-Alive (6-Hour Throttle in `/health`)**:
  - `GET|HEAD /health` returns HTTP `200` immediately on 10-minute `cron-job.org` pings.
  - At most once every **6 hours** (`21,600` seconds), `/health` executes one lightweight Supabase PostgREST read (`categories` `select("id").limit(1)`). This prevents Supabase Free Tier auto-pausing (7 days inactivity) without adding unnecessary DB queries every 10 minutes.
- **750-Hour Monthly Budget Note**: A single always-awake Render Free web service uses `24 * 31 = 744` hours/month, fitting inside the 750 free hours/month quota provided no second Render service runs concurrently on the same account.

---

## 6. PWA Installation Verification (Android & iOS)

1. Open `https://shop-price.onrender.com/` (or `http://localhost:8000/` on desktop Chromium for local manifest testing).
2. Verify `/static/manifest.json` loads with `display: "standalone"`, `start_url: "/"`, and maskable `192x192` + `512x512` icons.
3. Verify `/static/sw.js` registers cleanly (`navigator.serviceWorker.ready`) and caches `/static/*` plus `/offline` fallback.
4. **Android (Chrome)**: Tap browser menu (`⋮`) → **Install app** / **Add to Home screen** → confirm standalone launch without browser address bar.
5. **iOS (Safari)**: Tap **Share** (`□↑`) → **Add to Home Screen** → confirm home screen icon, app title `ShopPrice`, and standalone launch.
6. **Offline Test**: Enable Airplane Mode on the phone, reopen ShopPrice from the home screen, and confirm cached pages render or `/offline` displays a clear elderly-friendly retry notice.
