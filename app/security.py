"""CSRF protection and security header helpers."""

import hmac
import secrets

from fastapi import HTTPException, Request, Response

from app.config import get_settings

CSRF_COOKIE_NAME = "csrf_token"
CSRF_HEADER_NAME = "X-CSRF-Token"


def get_or_create_csrf_token(request: Request) -> str:
    """Return existing CSRF token from cookie/state or generate a new one."""
    existing = getattr(request.state, "csrf_token", None) or request.cookies.get(
        CSRF_COOKIE_NAME
    )
    if existing:
        request.state.csrf_token = existing
        return existing
    token = secrets.token_urlsafe(32)
    request.state.csrf_token = token
    return token


def set_csrf_cookie(response: Response, token: str) -> None:
    """Attach the CSRF token cookie to the HTTP response."""
    settings = get_settings()
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.app_env == "production",
        path="/",
    )


def verify_csrf_token(request: Request, form_token: str | None = None) -> None:
    """Verify CSRF token from form field or X-CSRF-Token header against cookie."""
    cookie_token = request.cookies.get(CSRF_COOKIE_NAME, "")
    header_token = request.headers.get(CSRF_HEADER_NAME, "")
    candidate = (form_token or header_token or "").strip()
    if not cookie_token or not candidate or not hmac.compare_digest(cookie_token, candidate):
        raise HTTPException(status_code=403, detail="Invalid or missing CSRF token.")
