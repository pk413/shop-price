---
trigger: always_on
---

# Security & Git Safety Rules

- **Secrets Protection**: Never read, print, log, or commit `.env` or `.env.*` (only `.env.example` with safe placeholders). Never expose `SUPABASE_SERVICE_ROLE_KEY` outside the Python backend.
- **Git & PR Guardrails**: Never run `git commit` or `git push` without explicit user authorization, and never auto-merge pull requests.
- **Cookies & CSRF**: Enforce `HttpOnly=True`, `SameSite=Lax`, and `Secure=(APP_ENV == "production")` on session cookies; validate CSRF form tokens + `X-CSRF-Token` HTMX headers + `Origin`/`Sec-Fetch-Site` on state changes.
- **Auth & Upload Hardening**: Rate-limit `/login` and `/register` (10 req/min/IP); validate `product_image` uploads by max 2 MB, allowed MIME (`image/jpeg`, `image/png`, `image/webp`), magic bytes, and Pillow verification stored at `{user_id}/{uuid}.{ext}`.
- **Security Headers & Review**: Enforce strict `Content-Security-Policy` (`script-src 'self'`, `object-src 'none'`, `frame-ancestors 'none'`), `X-Content-Type-Options: nosniff`, `Referrer-Policy`, and run CodeRabbit CLI before committing.
