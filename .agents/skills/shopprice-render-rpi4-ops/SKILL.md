---
name: shopprice-render-rpi4-ops
description: >-
  Operations runbook for Raspberry Pi 4 local CLI dev/testing and Render Free Tier production
  (512MB RAM, --workers 1, --proxy-headers, ephemeral disk, cron-job.org /health keep-alive).
---

# ShopPrice Render & Raspberry Pi 4 Ops

Use this skill when editing `render.yaml`, `DEPLOYMENT.md`, Uvicorn startup commands, `/health` keep-alive logic, or Raspberry Pi 4 local test workflows.

## 1. Production: Render Free Tier (`render.yaml`)
- **Service Name & Region**: `shop-price`, `region: singapore`, `plan: free`, `PYTHON_VERSION: 3.11.11`, `APP_ENV=production`.
- **Free-Tier Constraints**: **512 MB RAM**, **750 free hours/month**, **ephemeral local disk** (never persist uploaded images or SQLite locally — always use Supabase Storage & PostgreSQL), automatic HTTPS terminated at Render proxy.
- **Exact Start Command**:
  ```bash
  uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --proxy-headers --forwarded-allow-ips="*"
  ```
  - `--workers 1` keeps memory safely inside 512 MB RAM.
  - `--proxy-headers --forwarded-allow-ips="*"` ensures FastAPI trusts Render's `X-Forwarded-Proto: https` for `Secure` cookies and origin checks.

## 2. Keep-Alive Architecture (Zero `APScheduler`)
- **Do NOT run `APScheduler`** in target production to save RAM and simplify single-worker lifecycle.
- **`cron-job.org` (Free Tier)**: Configured externally to send `GET https://shop-price.onrender.com/health` every **10 minutes** so Render's free web service does not spin down.
- **Throttled Supabase Ping (`FR-12`)**: `GET|HEAD /health` returns HTTP `200` immediately and executes at most **1 lightweight PostgREST read** (`categories.select("id").limit(1)`) once every **6 hours** (throttled in-memory) so Supabase Free Tier never pauses while avoiding unnecessary DB queries on every 10-minute probe.

## 3. Local Dev & Testing: Raspberry Pi 4 CLI
- **Local URL**: `http://localhost:8000` with `APP_ENV=development` (`Secure=False` cookies so HTTP LAN/localhost testing works cleanly).
- **Start Command**:
  ```bash
  .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
  ```
- **Verification Gates**:
  - Unit & API tests: `PYTHONPATH=. .venv/bin/pytest tests/ -v --ignore=tests/e2e`
  - E2E & PWA tests: `PYTHONPATH=. .venv/bin/pytest tests/e2e/ -v`
  - Lint: `ruff check .`
