# ShopPrice — Project Rules & Agent Guidelines

## 1. Tech Stack (Strict)
- **Language**: Python only (backend, CLI, and server-rendered/simple frontend).
- **Frontend**: Simple, lightweight frontend only (e.g., FastAPI/Flask + Jinja2 templates + vanilla CSS/JS or HTMX). **Strictly NO React, NO Node.js, NO npm/webpack/vite.**
- **Application Type**: Strictly a **Progressive Web App (PWA)** (`manifest.json`, service worker `sw.js`, installable, offline-capable).
- **Database & Auth**: **Supabase** (PostgreSQL + Supabase Auth).
- **Target Runtime**: **Raspberry Pi 4 (CLI)** for local testing and execution.

## 2. Design & Code Quality
- **No AI Slop**: Write clean, idiomatic, minimal, production-grade Python. Avoid boilerplate bloat, generic placeholder text, or unnecessary abstractions.
- **Senior Designer UI/UX**: Do not use default Antigravity UI/UX templates. Use **UI/UX Pro Max** and **Impeccable** skills for design—craft intentional typography, spacing, contrast, responsive mobile-first PWA layouts, and accessible interactions.

## 3. Security & Secrets (Non-Negotiable)
- **Never commit or push `.env`**: `.env` and `.env.*` (except `.env.example`) must remain in `.gitignore`. Never expose API keys, `SUPABASE_SERVICE_ROLE_KEY`, or secrets in client-side code, logs, or GitHub.
- **Database Security (Supabase)**:
  - Enable **Row Level Security (RLS)** on every table.
  - Write explicit, least-privilege RLS policies (`auth.uid() = user_id`, etc.).
  - Never expose `service_role` keys to the frontend or public endpoints.
  - Validate and sanitize all inputs on the Python backend.
  - Use `supabase-postgres-best-practices` and `supabase` skills before writing any schema, migration, or RLS policy.
- **Supabase Keep-Alive**: Configure a lightweight keep-alive mechanism (e.g., scheduled health-check query or `pg_cron` / periodic Python ping) so the Supabase project does not go idle or sleep.

## 4. Workflow & Tooling
- **Brainstorming**: Use the `brainstorming` skill (Superpowers) before designing new features or architecture.
- **Agents & Loops**: Use **Roo Code**, **Ralph Loop**, and **Ponytail** where appropriate for structured agentic development and iteration.
- **Code Review**: Use **CodeRabbit** (`code-review` skill / `code-reviewer` subagent) to review all changes before committing or pushing.
- **GitHub Authorization**: **NEVER** push directly to GitHub (`git push`) without explicit user authorization.
- **Testing**: Use **Playwright** for end-to-end/PWA verification and test on the **Raspberry Pi 4 CLI** before reporting completion.
