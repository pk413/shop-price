"""ShopPrice FastAPI application entry point."""

from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.routers import admin, auth, home, metrics
from app.services.keepalive import ping_supabase_throttled

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

app = FastAPI(title="ShopPrice", version="0.1.0")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
app.include_router(auth.router)
app.include_router(home.router)
app.include_router(admin.router)
app.include_router(metrics.router)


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
