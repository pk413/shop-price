---
name: shop-price-workflow
description: >-
  Project workflow for ShopPrice: Python-only PWA with Supabase (PostgreSQL + Auth + RLS),
  keep-alive, senior UI/UX, Superpowers brainstorming, CodeRabbit review, and Raspberry Pi 4 CLI testing.
---

# ShopPrice Development Workflow

Follow this workflow for any feature, bugfix, or change in `ShopPrice`.

## 1. Brainstorm & Plan
- Activate the `brainstorming` skill (Superpowers) before designing new features or making architectural decisions.
- Keep the architecture strictly **Python-only** (no React, no Node.js) and **PWA-first** (`manifest.json`, service worker, offline fallback, mobile-first).

## 2. Database & Security (Supabase)
- Before creating or modifying tables, migrations, or RLS policies, read and follow the `supabase` and `supabase-postgres-best-practices` skills.
- **Mandatory security checks**:
  - RLS enabled on all public tables.
  - Strict least-privilege policies; no public/anon write access unless explicitly required.
  - `SUPABASE_SERVICE_ROLE_KEY` used only on the Python backend, never sent to the browser.
  - `.env` is gitignored and never staged or pushed.
- **Keep-Alive**: Ensure the Supabase keep-alive job/endpoint is active so the database does not go idle or sleep.

## 3. UI/UX Standards
- Use **UI/UX Pro Max** and **Impeccable** skills for design.
- Design like a senior product designer: intentional color palette, clean typography, clear visual hierarchy, and responsive PWA layout.
- Avoid generic/default UI templates and AI slop.

## 4. Development, Review & Test
- Leverage **Roo Code**, **Ralph Loop**, and **Ponytail** for iterative agentic workflows when helpful.
- Run **CodeRabbit** (`code-review` skill) on local changes before committing.
- Run **Playwright** for browser/PWA testing and verify on the **Raspberry Pi 4 CLI** (`python3` / `pytest` / local server) including the PWA manifest and service worker.
- **Do NOT run `git push` without explicit user authorization.**
