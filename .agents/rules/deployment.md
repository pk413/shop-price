---
trigger: model_decision
description: "Apply whenever editing render.yaml, Uvicorn commands, /health keep-alive, PWA service workers, or Raspberry Pi 4 test scripts."
---

# Deployment, Keep-Alive & Raspberry Pi 4 Ops

- **Render Free Tier Production**: Region `singapore`, `plan: free`, Python `3.11.11`, `APP_ENV=production`, 512 MB RAM ceiling, 750 free hours/month, ephemeral disk (no local persistent uploads).
- **Production Uvicorn Command**:
  `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --proxy-headers --forwarded-allow-ips="*"`
- **Keep-Alive (No `APScheduler`)**: Remove `APScheduler` to conserve RAM. Rely on external `cron-job.org` pinging `GET https://shop-price.onrender.com/health` every 10 minutes, while `GET|HEAD /health` throttles lightweight Supabase PostgREST reads (`categories.select("id").limit(1)`) to once every 6 hours.
- **Raspberry Pi 4 Local CLI**: Run dev/tests on `http://localhost:8000` with `APP_ENV=development` (`Secure=False` cookies), and verify with `ruff check .`, `pytest tests/ -v --ignore=tests/e2e`, and `pytest tests/e2e/ -v`.
