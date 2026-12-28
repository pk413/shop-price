"""ShopPrice FastAPI application entry point."""

from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.db import get_supabase_client
from app.rbac import STORE_COOKIE, get_user_stores
from app.routers import admin, auth, home, metrics, profile
from app.routers.auth import get_current_user
from app.security import CSRF_COOKIE_NAME, get_or_create_csrf_token, set_csrf_cookie
from app.services.keepalive import ping_supabase_throttled

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

app = FastAPI(title="ShopPrice", version="0.1.0")
app.add_middleware(GZipMiddleware, minimum_size=500)


@app.middleware("http")
async def security_and_csrf_middleware(request: Request, call_next):
    """Ensure CSRF cookie is set and attach defense-in-depth security headers."""
    if request.url.path == "/health":
        return await call_next(request)
    token = get_or_create_csrf_token(request)
    request.state.user = get_current_user(request)
    request.state.stores = []
    request.state.active_store_id = request.cookies.get(STORE_COOKIE, "")
    request.state.role = "owner"
    if request.state.user and not request.url.path.startswith("/static/"):
        client = get_supabase_client(
            use_service_role=False, access_token=request.cookies.get(auth.SESSION_COOKIE)
        )
        stores = get_user_stores(client, request.state.user["id"])
        request.state.stores = stores
        if stores:
            active = next(
                (s for s in stores if s["id"] == request.state.active_store_id),
                stores[0],
            )
            request.state.active_store_id = active["id"]
            request.state.role = active["role"]
    response = await call_next(request)
    if CSRF_COOKIE_NAME not in request.cookies:
        set_csrf_cookie(response, token)
    response.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: https:; connect-src 'self'; font-src 'self'; "
        "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
    )
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(self), microphone=(), geolocation=()"
    )
    if request.state.user and not request.url.path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "no-store, private")
        response.headers.setdefault("X-Robots-Tag", "noindex, nofollow")
    return response


app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
app.include_router(auth.router)
app.include_router(home.router)
app.include_router(admin.router)
app.include_router(metrics.router)
app.include_router(profile.router)


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    """Serve the 192x192 PNG icon for /favicon.ico requests."""
    return FileResponse(BASE_DIR / "static" / "icons" / "icon-192.png", media_type="image/png")


@app.api_route("/health", methods=["GET", "HEAD"])
def health_check(request: Request) -> Response:
    """Return service health status and run 6h-throttled Supabase keep-alive."""
    ping_supabase_throttled()
    if request.method == "HEAD":
        return Response(status_code=200)
    settings = get_settings()
    return JSONResponse(
        {
            "status": "ok",
            "app": settings.app_name,
            "env": settings.app_env,
            "supabase_configured": bool(settings.supabase_url and settings.supabase_anon_key),
        }
    )


@app.get("/offline", response_class=HTMLResponse)
async def offline(request: Request) -> HTMLResponse:
    """Render the offline fallback page for the PWA."""
    return templates.TemplateResponse(request, "offline.html", {"active_page": "offline"})
