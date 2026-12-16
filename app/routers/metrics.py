"""Metrics router: individual product price tracker & hike/drop analytics."""

import logging
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from app.db import get_supabase_client
from app.rbac import get_request_role, has_permission
from app.routers.auth import SESSION_COOKIE, get_current_user
from app.services.pricing import enrich_logs_with_previous

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/metrics")
BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


@router.get("", response_class=HTMLResponse)
def metrics_page(
    request: Request,
    start_date: str | None = Query(default=None),
    end_date: str | None = Query(default=None),
    product_id: str | None = Query(default=None),
):
    """Render the Metrics page with hike/drop/stable counts and price history."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "metrics"):
        return Response("Forbidden", status_code=403)

    clean_start = (start_date or "").strip() or None
    clean_end = (end_date or "").strip() or None
    date_error: str | None = None
    try:
        parsed_start = date.fromisoformat(clean_start) if clean_start else None
        parsed_end = date.fromisoformat(clean_end) if clean_end else None
        if parsed_start and parsed_end and parsed_start > parsed_end:
            date_error = "From Date must be on or before To Date."
    except ValueError:
        date_error = "Invalid date format. Please use YYYY-MM-DD."

    token = request.cookies.get(SESSION_COOKIE)
    client = get_supabase_client(use_service_role=False, access_token=token) or get_supabase_client(
        use_service_role=True
    )
    products, history = [], []
    counts = {"hike": 0, "drop": 0, "stable": 0}
    load_error = False

    if client is not None and not date_error:
        try:
            prod_res = (
                client.table("products")
                .select("id, name, unit_type")
                .eq("user_id", user["id"])
                .order("name")
                .execute()
            )
            products = prod_res.data or []
            prod_map = {p["id"]: p["name"] for p in products}

            log_query = (
                client.table("purchase_logs")
                .select(
                    "purchase_date, created_at, product_id, vendor_name, unit_cost_price, "
                    "vendor_bulk_price, margin_percent, previous_unit_price, "
                    "selling_price_per_unit, price_trend"
                )
                .eq("user_id", user["id"])
            )
            if product_id:
                log_query = log_query.eq("product_id", product_id)
            if clean_start:
                log_query = log_query.gte("purchase_date", clean_start)
            if clean_end:
                log_query = log_query.lte("purchase_date", clean_end)

            log_res = (
                log_query.order("purchase_date", desc=True)
                .order("created_at", desc=True)
                .execute()
            )
            seen_products: set[str] = set()
            for row in log_res.data or []:
                pid = row["product_id"]
                trend = row.get("price_trend", "stable")
                if pid not in seen_products and trend in counts:
                    counts[trend] += 1
                    seen_products.add(pid)
                if len(history) < 200:
                    history.append({**row, "product_name": prod_map.get(pid, "Unknown")})
            history = enrich_logs_with_previous(history)
        except Exception as exc:
            logger.warning("Failed to load metrics: %s", exc)
            load_error = True

    is_htmx = request.headers.get("HX-Request", "").lower() == "true"
    template_name = "partials/metrics_results.html" if is_htmx else "metrics.html"
    return templates.TemplateResponse(
        request,
        template_name,
        {
            "active_page": "metrics",
            "products": products,
            "history": history,
            "counts": counts,
            "start_date": clean_start or "",
            "end_date": clean_end or "",
            "selected_product_id": product_id or "",
            "load_error": load_error or bool(date_error),
        },
        status_code=400 if date_error else 200,
        headers={"Vary": "HX-Request"},
    )
