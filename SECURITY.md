# ShopPrice Security Policy & Threat Model

## 1. Security Architecture & Trust Boundaries

ShopPrice handles multi-tenant Kirana store pricing, wholesale purchase logs, and optional product images backed by Supabase (PostgreSQL + Auth + Storage) and served via FastAPI + Jinja2 + HTMX.

```text
Browser / Mobile PWA (Untrusted Client)
   │  HTTPS (Render) / HTTP localhost (RPi 4 Dev)
   │  Cookies: HttpOnly, SameSite=Lax, Secure=(APP_ENV == "production")
   │  CSRF: Form token + X-CSRF-Token (HTMX) + Origin / Sec-Fetch-Site
   ▼
FastAPI Backend (Python-Only Trust Boundary)
   │  Uses SUPABASE_ANON_KEY + User JWT for RLS-enforced queries
   │  Holds SUPABASE_SERVICE_ROLE_KEY strictly on server (never exposed to clients)
   ▼
Supabase PostgreSQL + Storage (Database-Enforced Isolation)
   │  RLS enabled on categories, products, purchase_logs, and storage.objects
   │  Least-privilege TO authenticated policies using (select auth.uid()) = user_id
```

### Non-Negotiable Secret Rules
- **`.env` Protection**: `.env` and `.env.*` (except `.env.example`) are strictly blocked in `.gitignore`. Never read, log, print, commit, or push `.env`.
- **`SUPABASE_SERVICE_ROLE_KEY` Isolation**: Strictly backend-only. Never serialize into Jinja2 templates, JSON responses, HTML attributes, service workers, client JS, or error messages. User-scoped CRUD routes must use the authenticated user's session token under RLS rather than bypassing RLS.
- **`SESSION_SECRET_KEY` / `APP_SECRET_KEY`**: Generated via Render `generateValue: true` in production and stored only in `.env` for local Raspberry Pi 4 development.

---

## 2. Threat Model & Mitigations

| Threat | Attack Vector | Mitigation in ShopPrice |
|---|---|---|
| Cross-Tenant Data Leak (IDOR / BOLA) | Crafted `product_id`, `category_id`, or `purchase_date` parameters | Database-enforced RLS on `categories`, `products`, and `purchase_logs` with `TO authenticated` and `(select auth.uid()) = user_id` (`USING` + `WITH CHECK`). |
| Cross-Site Request Forgery (CSRF) | Malicious third-party form or fetch against `/login`, `/admin/*`, `/logout` | Double-submit / synchronizer CSRF token on HTML forms + `X-CSRF-Token` header on HTMX requests + `Origin` / `Sec-Fetch-Site: cross-site` rejection. |
| Session Hijacking (XSS / Sniffing) | JS `document.cookie` read or plaintext cookie interception | `HttpOnly=True`, `SameSite=Lax`, `Secure=(APP_ENV == "production")`, plus strict CSP restricting inline/external scripts. |
| Brute-Force Auth / Credential Stuffing | Automated POST floods to `/login` or `/register` | In-memory sliding-window rate limiter (`10 req / 60s / IP`, returning HTTP `429`) with bounded stale-IP pruning. |
| Malicious File Upload / Polyglot Image | Spoofed `Content-Type`, oversized payload, SVG/HTML XSS, corrupt binary | Max 2 MB (`2,097,152` bytes), strict MIME allowlist (`image/jpeg`, `image/png`, `image/webp`), magic-byte check, Pillow `Image.verify()` decode, and UUID-scoped object key `{user_id}/{uuid}.{ext}`. |
| Cross-Site Scripting (XSS) & Clickjacking | Unescaped user strings or iframe embedding | Jinja2 auto-escaping enabled, strict `Content-Security-Policy` (`frame-ancestors 'none'`, `object-src 'none'`), `X-Content-Type-Options: nosniff`. |
| Financial / Precision Tampering | Negative prices, zero bulk quantity, `NaN`/`Inf`, float drift | `NUMERIC(12,2)` / `NUMERIC(12,3)` DB types, SQL `CHECK` constraints, `Decimal.is_finite()` checks, and backend recomputation of `unit_cost`, `selling_price`, and `margin_percent`. |

---

## 3. Cookie & Session Management

Session cookies (`shopprice_access_token`) and CSRF cookies follow environment-aware security rules:

| Attribute | Local Dev (`APP_ENV=development`) | Production (`APP_ENV=production`) | Rationale |
|---|---|---|---|
| `HttpOnly` | `True` | `True` | Blocks `document.cookie` access from JavaScript. |
| `SameSite` | `"lax"` | `"lax"` | Blocks cross-site POSTs while allowing top-level navigation. |
| `Secure` | `False` | `True` | Allows `http://localhost:8000` on Raspberry Pi 4 CLI; enforces HTTPS on Render. |
| `Max-Age` | `3600` (1 hour) | `3600` (1 hour) | Limits session lifetime; cleared cleanly via `POST /logout`. |

---

## 4. CSRF Defense-in-Depth

All state-changing routes (`POST /login`, `POST /register`, `POST /logout`, `POST /admin/categories`, `POST /admin/categories/{cat_id}/delete`, `POST /admin/log`) require:
1. **Header Origin Verification**: Reject requests where `Sec-Fetch-Site == "cross-site"` or where `Origin` netloc differs from `request.base_url.netloc` with HTTP `403`.
2. **Synchronizer / Double-Submit CSRF Token**:
   - Standard HTML forms include `<input type="hidden" name="csrf_token" value="...">`.
   - HTMX requests include the `X-CSRF-Token` header via `hx-headers` or `htmx:configRequest` event listener in `app/static/js/app.js`.
   - Tokens are compared with `hmac.compare_digest` on the server; missing or mismatched tokens return HTTP `403`.

---

## 5. Authentication Rate Limiting & Password Policy

- **Rate Limiting**: `/login` and `/register` enforce a per-IP sliding window (`RATE_LIMIT_MAX = 10` attempts per `RATE_LIMIT_WINDOW_SEC = 60`). Exceeding the limit returns HTTP `429 Too Many Requests` without hitting Supabase Auth. Stale buckets are pruned under lock so memory remains bounded on Render's 512 MB plan.
- **Behind Render Proxy**: Uvicorn runs with `--proxy-headers --forwarded-allow-ips="*"` so `request.client.host` reflects the real client IP forwarded by Render's TLS terminator rather than a single internal proxy IP.
- **Password Policy**: Minimum 8 characters, at least one ASCII letter and one digit, validated server-side before `supabase.auth.sign_up`.

---

## 6. Image Upload Hardening (`product-images`)

Product images uploaded on `POST /admin/log` go through a 5-stage validation pipeline before touching Supabase Storage:
1. **Size Limit**: Reject empty (`0` bytes) or oversized (`> 2,097,152` bytes / 2 MB) uploads.
2. **MIME Allowlist**: Accept only `image/jpeg`, `image/png`, `image/webp` (strictly reject `image/svg+xml`, `text/html`, etc.).
3. **Magic-Byte Signature Check**:
   - JPEG: starts with `\xff\xd8\xff`
   - PNG: starts with `\x89PNG\r\n\x1a\n`
   - WebP: starts with `RIFF....WEBP`
4. **Pillow Decode Verification**: Open payload in memory via `PIL.Image.open(BytesIO(content)).verify()` to reject polyglots and malformed headers.
5. **UUID Path Scoping & Storage RLS**: Upload strictly to `{user_id}/{uuid4().hex}.{ext}` inside the private `product-images` bucket (`file_size_limit = 2097152`, `allowed_mime_types = ['image/jpeg', 'image/png', 'image/webp']`). `storage.objects` policies enforce `TO authenticated` and `(select auth.uid())::text = (storage.foldername(name))[1]` for `SELECT`, `INSERT`, `UPDATE`, and `DELETE`. Never allow `anon` writes.

---

## 7. Security Headers & Content Security Policy (CSP)

Every HTML and API response should set:
- `Content-Security-Policy`: `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' https://*.supabase.co data: blob:; connect-src 'self'; font-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'`
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy: camera=(), microphone=(), geolocation=()`

*(Note: Self-hosting HTMX in `app/static/js/` removes any need for external script CDNs in `script-src`.)*

---

## 8. Supabase Database & RLS Security Checklist

- RLS enabled on `public.categories`, `public.products`, `public.purchase_logs`, and `storage.objects`.
- Separate `SELECT`, `INSERT`, `UPDATE`, and `DELETE` policies scoped `TO authenticated` (never deprecated `auth.role()`).
- Ownership predicates wrapped in `(select auth.uid()) = user_id` for PostgreSQL `initPlan` caching.
- `UPDATE` policies include both `USING` and `WITH CHECK` to prevent `user_id` reassignment.
- Zero `SECURITY DEFINER` functions in `public`; views (if added later) must use `WITH (security_invoker = true)`.

---

## 9. CodeRabbit CLI Security & Quality Gate

Run CodeRabbit locally on the Raspberry Pi 4 before opening a PR or committing:

```bash
PATH="$HOME/.local/bin:$PATH" coderabbit review --plain
```

For branch diffs against `main`:

```bash
PATH="$HOME/.local/bin:$PATH" coderabbit review --plain --base main
```

### Pre-Commit Security Verification Checklist
- [ ] Zero `.env` or secret files staged (`git status` shows no `.env`, `*.pem`, `*.key`).
- [ ] Zero React/Node files (`package.json`, `node_modules/`, `*.jsx`, `*.tsx`).
- [ ] All tables and `storage.objects` have RLS enabled and `(select auth.uid())` checks.
- [ ] `SUPABASE_SERVICE_ROLE_KEY` appears only in server-side configuration docs/helpers, never templates/JS.
- [ ] `pytest tests/ -v --ignore=tests/e2e` and `pytest tests/e2e/ -v` pass cleanly.
- [ ] `coderabbit review --plain` reports zero unresolved critical security issues.
