# ShopPrice — Kirana Store Price Tracker (PWA)

Python-only, elderly-friendly Progressive Web App (PWA) for Kirana store bulk-to-unit price tracking, powered by **FastAPI**, **Jinja2**, **Supabase (PostgreSQL + Auth + RLS)**, and **Raspberry Pi 4 CLI**.

## Quick Start (Raspberry Pi 4 CLI)

1. **Create virtual environment & install dependencies**:
   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```

2. **Configure `.env`** (never commit `.env` to GitHub):
   ```bash
   cp .env.example .env
   chmod 600 .env
   # Fill in SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY, APP_SECRET_KEY
   ```

3. **Run the server**:
   ```bash
   .venv/bin/uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```

4. **Run tests**:
   ```bash
   PYTHONPATH=. .venv/bin/pytest tests/ -v --ignore=tests/e2e
   ```
