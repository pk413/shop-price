"""Supabase Authentication & HttpOnly session cookie management."""

import re
import threading
import time
from collections import defaultdict, deque
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.db import get_supabase_client
from app.rbac import STORE_COOKIE
from app.security import verify_csrf_token

router = APIRouter()
BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

SESSION_COOKIE = "shopprice_access_token"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
RATE_LIMIT_MAX = 10
RATE_LIMIT_WINDOW_SEC = 60
_AUTH_ATTEMPTS: dict[str, deque[float]] = defaultdict(deque)
USER_CACHE_TTL_SEC = 60
_USER_CACHE: dict[str, tuple[float, dict]] = {}
_USER_CACHE_LOCK = threading.Lock()
_AUTH_LOCK = threading.Lock()


def _is_rate_limited(client_ip: str) -> bool:
    now = time.monotonic()
    with _AUTH_LOCK:
        stale_ips = [
            ip for ip, b in _AUTH_ATTEMPTS.items()
            if not b or (now - b[-1]) > RATE_LIMIT_WINDOW_SEC
        ]
        for ip in stale_ips:
            del _AUTH_ATTEMPTS[ip]

        bucket = _AUTH_ATTEMPTS[client_ip]
        while bucket and (now - bucket[0]) > RATE_LIMIT_WINDOW_SEC:
            bucket.popleft()
        if len(bucket) >= RATE_LIMIT_MAX:
            return True
        bucket.append(now)
        return False


def _cookie_secure() -> bool:
    return get_settings().app_env == "production"


def _is_cross_site(request: Request) -> bool:
    sec_fetch_site = request.headers.get("sec-fetch-site", "").lower()
    if sec_fetch_site == "cross-site":
        return True
    origin = request.headers.get("origin")
    if origin and request.base_url.netloc:
        from urllib.parse import urlparse
        if urlparse(origin).netloc != request.base_url.netloc:
            return True
    return False


def get_current_user(request: Request) -> dict | None:
    """Return authenticated user dict from session cookie (60s TTL cache), or None."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    now = time.monotonic()
    with _USER_CACHE_LOCK:
        cached = _USER_CACHE.get(token)
        if cached and cached[0] > now:
            return dict(cached[1])
        if cached:
            _USER_CACHE.pop(token, None)
    client = get_supabase_client(use_service_role=False)
    if client is None:
        return None
    try:
        res = client.auth.get_user(token)
        if res and res.user:
            user_data = {"id": res.user.id, "email": res.user.email}
            with _USER_CACHE_LOCK:
                if len(_USER_CACHE) > 256:
                    expired = [k for k, (exp, _) in _USER_CACHE.items() if exp <= now]
                    for k in expired:
                        _USER_CACHE.pop(k, None)
                _USER_CACHE[token] = (now + USER_CACHE_TTL_SEC, user_data)
            return dict(user_data)
    except Exception:
        return None
    return None


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request) -> HTMLResponse:
    """Render the Login / Registration page."""
    return templates.TemplateResponse(
        request, "auth.html", {"active_page": "login", "error": None, "message": None}
    )


@router.post("/login")
def login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    csrf_token: str | None = Form(default=None),
):
    """Authenticate user with Supabase Auth and set HttpOnly session cookie."""
    verify_csrf_token(request, csrf_token)
    if _is_cross_site(request):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "error": "Cross-site requests are not allowed.", "message": None},
            status_code=403,
        )
    client_ip = request.client.host if request.client else "unknown"
    if _is_rate_limited(client_ip):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "error": "Too many attempts. Please wait a minute and try again.", "message": None},
            status_code=429,
        )
    clean_email = email.strip().lower()
    if not EMAIL_RE.match(clean_email) or not password:
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "error": "Please enter a valid email and password.", "message": None},
            status_code=400,
        )

    client = get_supabase_client(use_service_role=False)
    if client is None:
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "error": "Database is not configured yet.", "message": None},
            status_code=503,
        )

    try:
        auth_res = client.auth.sign_in_with_password({"email": clean_email, "password": password})
        if not auth_res.session or not auth_res.session.access_token:
            raise ValueError("Invalid credentials")
    except Exception:
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "error": "Incorrect email or password. Please try again.", "message": None},
            status_code=401,
        )

    response = RedirectResponse(url="/", status_code=303)
    response.set_cookie(
        key=SESSION_COOKIE,
        value=auth_res.session.access_token,
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(),
        max_age=3600,
    )
    return response


@router.get("/forgot-password", response_class=HTMLResponse)
def forgot_password_page(request: Request):
    """Render the self-service Forgot Password page."""
    return templates.TemplateResponse(
        request, "auth.html", {"active_page": "auth", "mode": "forgot"}
    )


@router.post("/forgot-password")
def forgot_password_submit(
    request: Request,
    email: str = Form(...),
    csrf_token: str | None = Form(default=None),
):
    """Trigger Supabase Auth password reset email without disclosing account existence."""
    verify_csrf_token(request, csrf_token)
    if _is_cross_site(request):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "auth", "mode": "forgot", "error": "Cross-site requests are not allowed.", "message": None},
            status_code=403,
        )
    client_ip = request.client.host if request.client else "unknown"
    if _is_rate_limited(client_ip):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "auth", "mode": "forgot", "error": "Too many attempts. Please wait a minute and try again.", "message": None},
            status_code=429,
        )
    clean_email = email.strip().lower()
    if not EMAIL_RE.match(clean_email):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "auth", "mode": "forgot", "error": "Please enter a valid email address.", "message": None},
            status_code=400,
        )
    client = get_supabase_client(use_service_role=False)
    if client is not None:
        from contextlib import suppress

        with suppress(Exception):
            client.auth.reset_password_for_email(clean_email)
    return templates.TemplateResponse(
        request,
        "auth.html",
        {
            "active_page": "auth",
            "mode": "forgot",
            "error": None,
            "message": "If an account exists for that email, a password reset link has been sent.",
        },
    )


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    """Render the registration page."""
    if get_current_user(request):
        return RedirectResponse(url="/", status_code=303)
    return templates.TemplateResponse(request, "auth.html", {"active_page": "auth", "mode": "register"})


@router.post("/register")
def register_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(default=""),
    full_name: str = Form(default=""),
    csrf_token: str | None = Form(default=None),
):
    """Register a new store owner account with Supabase Auth."""
    verify_csrf_token(request, csrf_token)
    if _is_cross_site(request):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "mode": "register", "error": "Cross-site requests are not allowed.", "message": None},
            status_code=403,
        )
    client_ip = request.client.host if request.client else "unknown"
    if _is_rate_limited(client_ip):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "mode": "register", "error": "Too many attempts. Please wait a minute and try again.", "message": None},
            status_code=429,
        )
    clean_email = email.strip().lower()
    if not EMAIL_RE.match(clean_email):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "mode": "register", "error": "Please enter a valid email address.", "message": None},
            status_code=400,
        )
    if len(password) < 8 or not any(c.isalpha() for c in password) or not any(c.isdigit() for c in password):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {
                "active_page": "login",
                "mode": "register",
                "error": "Password must be at least 8 characters and include a letter and a number.",
                "message": None,
            },
            status_code=400,
        )
    if confirm_password and confirm_password != password:
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "mode": "register", "error": "Passwords do not match.", "message": None},
            status_code=400,
        )

    client = get_supabase_client(use_service_role=False)
    if client is None:
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "mode": "register", "error": "Database is not configured yet.", "message": None},
            status_code=503,
        )

    try:
        signup_payload: dict = {"email": clean_email, "password": password}
        clean_name = full_name.strip()
        if clean_name:
            signup_payload["options"] = {"data": {"full_name": clean_name}}
        reg_res = client.auth.sign_up(signup_payload)
        if reg_res and reg_res.session and reg_res.session.access_token:
            settings = get_settings()
            res = RedirectResponse(url="/", status_code=303)
            res.set_cookie(
                key=SESSION_COOKIE,
                value=reg_res.session.access_token,
                httponly=True,
                samesite="lax",
                secure=settings.app_env == "production",
                path="/",
            )
            return res
    except Exception as exc:
        raw = str(exc)
        err_msg = (
            "Email limit reached. Please wait a few minutes or sign in if you already have an account."
            if "rate limit" in raw.lower()
            else (raw or "Could not create account. Please try again.")
        )
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "error": err_msg, "message": None},
            status_code=400,
        )

    return templates.TemplateResponse(
        request,
        "auth.html",
        {
            "active_page": "login",
            "error": None,
            "message": "Account created! Please check your email to confirm, then sign in.",
        },
    )


@router.post("/logout")
async def logout(
    request: Request,
    csrf_token: str | None = Form(default=None),
) -> RedirectResponse:
    """Clear session cookie, evict token cache, and redirect to Home."""
    verify_csrf_token(request, csrf_token)
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        with _USER_CACHE_LOCK:
            _USER_CACHE.pop(token, None)
    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie(SESSION_COOKIE)
    return response


@router.post("/stores/switch")
async def switch_store(
    request: Request,
    store_id: str = Form(...),
    csrf_token: str | None = Form(default=None),
) -> RedirectResponse:
    """Switch active store context for multi-store users."""
    verify_csrf_token(request, csrf_token)
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    settings = get_settings()
    response = RedirectResponse(url="/profile", status_code=303)
    response.set_cookie(
        key=STORE_COOKIE,
        value=store_id.strip(),
        httponly=True,
        samesite="lax",
        secure=settings.app_env == "production",
        path="/",
    )
    return response


@router.get("/change-password", response_class=HTMLResponse)
def change_password_page(request: Request):
    """Render password change page for authenticated users."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    return templates.TemplateResponse(
        request, "change_password.html", {"active_page": "password", "error": None, "message": None}
    )


@router.post("/change-password")
def change_password_submit(
    request: Request,
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    csrf_token: str | None = Form(default=None),
):
    """Update authenticated user's password in Supabase Auth."""
    verify_csrf_token(request, csrf_token)
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if new_password != confirm_password:
        return templates.TemplateResponse(
            request,
            "change_password.html",
            {"active_page": "password", "error": "Passwords do not match.", "message": None},
            status_code=400,
        )
    if len(new_password) < 8 or not any(c.isalpha() for c in new_password) or not any(c.isdigit() for c in new_password):
        return templates.TemplateResponse(
            request,
            "change_password.html",
            {
                "active_page": "password",
                "error": "Password must be at least 8 characters and include a letter and a number.",
                "message": None,
            },
            status_code=400,
        )

    token = request.cookies.get(SESSION_COOKIE, "")
    settings = get_settings()
    try:
        import httpx

        resp = httpx.put(
            f"{settings.supabase_url.rstrip('/')}/auth/v1/user",
            headers={
                "apikey": settings.supabase_anon_key,
                "Authorization": f"Bearer {token}",
            },
            json={"password": new_password},
            timeout=10.0,
        )
        if resp.status_code >= 400:
            raise ValueError(resp.text)
    except Exception:
        return templates.TemplateResponse(
            request,
            "change_password.html",
            {"active_page": "password", "error": "Could not update password. Please sign in again.", "message": None},
            status_code=400,
        )
    return templates.TemplateResponse(
        request,
        "change_password.html",
        {"active_page": "password", "error": None, "message": "Password updated successfully!"},
    )
