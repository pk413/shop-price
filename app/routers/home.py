"""Home page router: product-name-only search & dynamic category filtering."""

import logging
from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from app.db import get_supabase_client
from app.routers.auth import SESSION_COOKIE, get_current_user
from app.services.pricing import calculate_sub_prices
from app.services.storage import resolve_image_url

logger = logging.getLogger(__name__)
router = APIRouter()
BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def _fetch_home_data(
    q: str | None, category: str | None, access_token: str | None = None
) -> tuple[list[dict], list[str], bool]:
    """Fetch products with latest selling price and active categories from Supabase."""
    client = get_supabase_client(use_service_role=False, access_token=access_token)
    if client is None:
        return [], [], False

    try:
        cat_res = client.table("categories").select("id, name").order("name").execute()
        cat_map = {c["id"]: c["name"] for c in (cat_res.data or [])}

        prod_query = client.table("products").select(
            "id, name, category_id, image_url, unit_type, is_weight_based, is_active"
        )
        search_term = (q or "").strip()
        if search_term:
            prod_query = prod_query.ilike("name", f"%{search_term}%")
        prod_res = prod_query.order("name").execute()
        products_raw = [p for p in (prod_res.data or []) if p.get("is_active", True)]

        product_ids = [p["id"] for p in products_raw]
        latest_price: dict[str, Decimal] = {}
        if product_ids:
            logs_res = (
                client.table("purchase_logs")
                .select("product_id, selling_price_per_unit, purchase_date, created_at")
                .in_("product_id", product_ids)
                .order("purchase_date", desc=True)
                .order("created_at", desc=True)
                .execute()
            )
            for row in logs_res.data or []:
                pid = row["product_id"]
                if pid not in latest_price:
                    latest_price[pid] = Decimal(str(row["selling_price_per_unit"]))
    except Exception as exc:
        logger.warning("Failed to fetch home catalog: %s", exc)
        if access_token:
            return _fetch_home_data(q=q, category=category, access_token=None)
        return [], [], True

    active_categories = sorted(
        {cat_map[p["category_id"]] for p in products_raw if p.get("category_id") in cat_map}
    )

    selected_cat = (category or "").strip()
    search_lower = search_term.lower()

    items: list[dict] = []
    for p in products_raw:
        cat_name = cat_map.get(p.get("category_id"), "Uncategorized")
        if search_lower and search_lower not in p["name"].lower():
            continue
        if selected_cat and cat_name != selected_cat:
            continue

        price = latest_price.get(p["id"], Decimal("0.00"))
        sub_prices = calculate_sub_prices(price, is_weight_based=bool(p.get("is_weight_based", True)))
        items.append(
            {
                "id": p["id"],
                "name": p["name"],
                "category": cat_name,
                "image_url": resolve_image_url(client, p.get("image_url") or ""),
                "unit_type": p.get("unit_type", "kg"),
                "selling_price": f"{price:.2f}",
                "sub_prices": {k: f"{v:.2f}" for k, v in sub_prices.items()},
            }
        )

    return items, active_categories, False


@router.get("/", response_class=HTMLResponse)
def home_page(
    request: Request,
    q: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=60),
) -> HTMLResponse:
    """Render Sign-In when unauthenticated, or Home product lookup when authenticated."""
    user = get_current_user(request)
    if not user:
        return templates.TemplateResponse(
            request,
            "auth.html",
            {"active_page": "login", "error": None, "message": None},
            headers={"Vary": "HX-Request"},
        )
    products, categories, load_error = _fetch_home_data(
        q=q, category=category, access_token=request.cookies.get(SESSION_COOKIE)
    )
    is_htmx = request.headers.get("HX-Request", "").lower() == "true"
    template_name = "partials/product_grid.html" if is_htmx else "home.html"
    return templates.TemplateResponse(
        request,
        template_name,
        {
            "active_page": "home",
            "products": products,
            "categories": categories,
            "q": q or "",
            "selected_category": category or "",
            "load_error": load_error,
        },
        headers={"Vary": "HX-Request"},
    )
