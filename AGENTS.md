# ShopPrice — Project Rules & Agent Guidelines

## 1. Tech Stack (Strict)
- **Language**: Python 3.11+ only (`3.11.11` pinned for Render production; `3.13.5` supported on Raspberry Pi 4 CLI).
- **Frontend**: Lightweight server-rendered Python frontend only (**FastAPI** + **Uvicorn** + **Jinja2** + **HTMX** + **Vanilla CSS** + minimal **Vanilla JS**). **Strictly NO React, NO Node.js, NO `package.json`, NO `npm`/`npx`/`webpack`/`vite`.**
- **Application Type**: Strictly an installable, offline-capable **Progressive Web App (PWA)** (`manifest.json` with maskable 192px/512px icons, service worker `sw.js` with `/offline` fallback, Android/iOS installable).
- **Database, Auth & Storage**: **Supabase** Free Tier (PostgreSQL + Supabase Auth + Supabase Storage `product-images` bucket).
- **Target Runtime & Hosting**:
  - **Local Dev & Testing**: **Raspberry Pi 4 (CLI)** (`http://localhost:8000`, `APP_ENV=development` with `Secure=False` cookies).
  - **Production**: **Render Free Tier** (`render.yaml`, `shop-price`, `singapore` region, 512 MB RAM, 750 free hours/month, ephemeral disk, `--workers 1 --proxy-headers --forwarded-allow-ips="*"`, `APP_ENV=production` with `Secure=True` cookies).

## 2. Pricing, Database & UI/UX Standards
- **Monetary Precision & Sub-Unit Rounding**:
  - Use exact `NUMERIC` types in PostgreSQL and `Decimal` in Python for all monetary prices (`vendor_bulk_price`, `unit_cost_price`, `selling_price_per_unit`, `previous_unit_price`) — **never `FLOAT` for prices**.
  - `margin_percent` may be float (`DOUBLE PRECISION` in `schema.sql` with `CHECK (margin_percent >= -100)`).
  - Sub-unit of measurement prices (`500`, `250`, `100` for weight/volume units `kg`, `g`, `L`, `ml`) must be rounded **up** using `math.ceil` to whole Indian Rupees (`₹`); count-based (`pcs`) items return no sub-unit splits.
  - `purchase_logs` uses composite primary key `(purchase_date, id)`.
- **No AI Slop**: Write clean, idiomatic, minimal, production-grade Python. Avoid boilerplate bloat, generic placeholder text (`Lorem ipsum`), or unnecessary abstractions.
- **Senior Designer Kirana UI/UX**: Do not use default Antigravity UI/UX templates. Use **UI/UX Pro Max**, **Impeccable**, **Huashu Design**, and **Taste Skill** for design—craft WCAG AAA (7:1+) contrast, `18px+` body / `24px+` `tabular-nums` prices, `48px–56px` touch targets, color+icon+text trend badges, and zero generic purple/neon SaaS gradients.

## 3. Security & Secrets (Non-Negotiable)
- **Never read, commit, or push `.env`**: `.env` and `.env.*` (except `.env.example`) must remain in `.gitignore`. Never expose API keys, `SUPABASE_SERVICE_ROLE_KEY`, or secrets in client-side code, templates, logs, or GitHub.
- **Database & Storage Security (Supabase)**:
  - Enable **Row Level Security (RLS)** on every table (`categories`, `products`, `purchase_logs`) and `storage.objects` (`product-images` bucket).
  - Write explicit, least-privilege `SELECT`/`INSERT`/`UPDATE`/`DELETE` policies `TO authenticated` using `(select auth.uid()) = user_id`.
  - Never expose `SUPABASE_SERVICE_ROLE_KEY` to the frontend or public endpoints.
  - Validate and sanitize all inputs on the Python backend (including 2 MB max, MIME + magic-byte + Pillow image verification).
  - Consult `supabase-postgres-best-practices` and `supabase` skills before writing any schema, migration, or RLS policy.
- **Cookies, CSRF & Rate Limiting**:
  - `HttpOnly=True`, `SameSite=Lax`, `Secure=(APP_ENV == "production")`.
  - Enforce CSRF tokens on forms, `X-CSRF-Token` on HTMX requests, `Origin`/`Sec-Fetch-Site` validation, and sliding-window rate limiting on `/login` and `/register`.
- **Keep-Alive (No `APScheduler`)**: Exclude `APScheduler` from the target runtime to preserve Render's 512 MB RAM ceiling. Use external **`cron-job.org`** (`GET https://shop-price.onrender.com/health` every 10 minutes) paired with a 6-hour throttled lightweight Supabase PostgREST read (`categories` `select("id").limit(1)`) inside `GET|HEAD /health`.

## 4. Workflow & Tooling
- **Brainstorming**: Use the `brainstorming` skill (Superpowers) before designing new features or architecture.
- **Agents & Loops**: Use **Ralph Loop**, **Conductor**, and project skills/rules in `.agents/` for structured agentic development and iteration.
- **Code Review**: Use **CodeRabbit** (`PATH="$HOME/.local/bin:$PATH" coderabbit review --plain`) to review all changes before committing or opening a PR.
- **GitHub Authorization**: **NEVER** run `git push` to `main` or without explicit user authorization; **NEVER** auto-merge PRs.
- **Testing**: Run `pytest` unit/API checks and **Playwright** E2E/PWA verification on the **Raspberry Pi 4 CLI** before reporting completion.
