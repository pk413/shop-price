---
name: shopprice-security-auditor
description: >-
  Security audit checklist for ShopPrice: Supabase RLS (select auth.uid()) = user_id,
  HttpOnly/Secure/SameSite=Lax cookies, CSRF tokens, auth rate limits, Pillow image validation, CSP, and CodeRabbit gate.
---

# ShopPrice Security Auditor

Use this skill whenever implementing, reviewing, or documenting authentication, database schemas, RLS policies, file uploads, middleware, or CI/CD security controls.

## 1. Secrets & Repository Hygiene
- **Never** read, print, log, or commit `.env` or `.env.*` (only `.env.example` with safe placeholders).
- `SUPABASE_SERVICE_ROLE_KEY` must stay strictly on the Python backend and never appear in HTML, JSON responses, logs, or client JS.
- Never run `git push` or auto-merge PRs without explicit user authorization.

## 2. Database & Storage RLS (Supabase PostgreSQL)
- Enable Row Level Security (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`) on `categories`, `products`, and `purchase_logs`.
- Enforce explicit least-privilege policies (`SELECT`, `INSERT`, `UPDATE`, `DELETE` `TO authenticated`) using **`(select auth.uid()) = user_id`** (`initPlan` optimization).
- Enforce `storage.objects` RLS on `bucket_id = 'product-images'` (`TO authenticated` and `(select auth.uid())::text = (storage.foldername(name))[1]`). Never allow anonymous writes.

## 3. Session, CSRF & Rate Limiting (`FR-04`, `FR-05`)
- **Session Cookies**: `HttpOnly=True`, `SameSite="Lax"`, `Secure=(APP_ENV == "production")` (`False` on local RPi 4 HTTP, `True` on Render HTTPS).
- **CSRF Protection**: Validate synchronizer/double-submit CSRF token on every state-changing form AND `X-CSRF-Token` header on HTMX requests, paired with `Origin` / `Sec-Fetch-Site` same-origin checks.
- **Auth Rate Limiting**: Enforce sliding-window IP throttling (e.g., `10 req/min/IP`) on `POST /login` and `POST /register` returning `429 Too Many Requests`.
- **Password Policy**: Minimum 8 characters containing at least one letter and one digit.

## 4. Image Upload & Response Headers (`FR-08`)
- **Image Uploads (`product_image`)**:
  - Enforce **2 MB** maximum file size.
  - Allow only `image/jpeg`, `image/png`, `image/webp`.
  - Verify both **magic-byte signature** and **`Pillow` (`Image.verify()`)** integrity before upload.
  - Store at UUID-scoped path `{user_id}/{uuid}.{ext}` (never trust original filename).
- **Security Headers**:
  - `Content-Security-Policy` restricting `script-src` to `'self'` (local static HTMX/JS), `object-src 'none'`, `frame-ancestors 'none'`.
  - `X-Content-Type-Options: nosniff`
  - `Referrer-Policy: strict-origin-when-cross-origin`

## 5. CodeRabbit CLI Gate
- Run `PATH="$HOME/.local/bin:$PATH" coderabbit review --plain` (or `--base main` on feature branches) before committing and resolve all critical/high findings.
