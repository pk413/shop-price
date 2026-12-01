"""Supabase Authentication & HttpOnly session cookie management."""

import re
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.db import get_supabase_client

router = APIRouter()
BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

SESSION_COOKIE = "shopprice_access_token"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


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


def get_current_user(request: Request) -> Optional[dict]:
    """Return authenticated user dict from session cookie, or None."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    client = get_supabase_client(use_service_role=False)
    if client is None:
        return None
    try:
        res = client.auth.get_user(token)
        if res and res.user:
            return {"id": res.user.id, "email": res.user.email}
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
):
    """Authenticate user with Supabase Auth and set HttpOnly session cookie."""
    if _is_cross_site(request):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "error": "Cross-site requests are not allowed.", "message": None},
            status_code=403,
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

    response = RedirectResponse(url="/admin", status_code=303)
    response.set_cookie(
        key=SESSION_COOKIE,
        value=auth_res.session.access_token,
        httponly=True,
        samesite="lax",
        secure=_cookie_secure(),
        max_age=3600,
    )
    return response


@router.post("/register")
def register_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
):
    """Register a new store owner account with Supabase Auth."""
    if _is_cross_site(request):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "error": "Cross-site requests are not allowed.", "message": None},
            status_code=403,
        )
    clean_email = email.strip().lower()
    if not EMAIL_RE.match(clean_email):
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "error": "Please enter a valid email address.", "message": None},
            status_code=400,
        )
    if len(password) < 8:
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "error": "Password must be at least 8 characters long.", "message": None},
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
        client.auth.sign_up({"email": clean_email, "password": password})
    except Exception:
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "error": "Could not create account. Please try again.", "message": None},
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
async def logout() -> RedirectResponse:
    """Clear session cookie and redirect to Home."""
    response = RedirectResponse(url="/", status_code=303)
    response.delete_cookie(SESSION_COOKIE)
    return response
