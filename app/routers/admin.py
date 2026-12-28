"""Admin router: bulk purchase logger, category manager, and filterable logs."""

import csv
import io
import logging
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from app.db import get_supabase_client
from app.rbac import get_request_role, has_permission
from app.routers.auth import SESSION_COOKIE, _is_cross_site, get_current_user
from app.security import verify_csrf_token
from app.services.pricing import (
    calculate_margin_from_selling,
    calculate_selling_from_margin,
    calculate_unit_cost,
    determine_price_trend,
    enrich_logs_with_previous,
)
from app.services.storage import upload_product_image

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin")
BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def _get_authed_client(user_id: str, access_token: str | None = None):
    """Return backend Supabase client authenticated with the user's JWT for RLS."""
    if access_token:
        client = get_supabase_client(use_service_role=False, access_token=access_token)
        if client is not None:
            return client
    return get_supabase_client(use_service_role=True) or get_supabase_client(use_service_role=False)


def _build_autocomplete_payload(
    products_rows: list[dict], log_rows: list[dict]
) -> tuple[list[dict], list[str]]:
    """Build product autofill records and unique vendor names from DB rows."""
    latest_by_pid: dict[str, dict] = {}
    vendors: list[str] = []
    seen_vendors: set[str] = set()

    for row in log_rows:
        pid = row.get("product_id")
        if pid and pid not in latest_by_pid:
            latest_by_pid[pid] = row
        vendor = (row.get("vendor_name") or "").strip()
        if vendor and vendor.lower() not in seen_vendors:
            seen_vendors.add(vendor.lower())
            vendors.append(vendor)

    products_out: list[dict] = []
    for prod in products_rows:
        log = latest_by_pid.get(prod.get("id", ""), {})
        unit_type = (prod.get("unit_type") or "kg").strip()
        is_weight = prod.get("is_weight_based")
        if is_weight is None:
            is_weight = unit_type in ("kg", "g", "L", "ml")
        qty_val = log.get("quantity_per_bulk")
        margin_val = log.get("margin_percent")
        products_out.append(
            {
                "name": prod.get("name") or "",
                "category_id": prod.get("category_id") or "",
                "classification": "weight" if is_weight else "individual",
                "unit_type": unit_type,
                "has_image": bool((prod.get("image_url") or "").strip()),
                "vendor_name": log.get("vendor_name") or "",
                "bulk_format": log.get("bulk_format") or "bag",
                "quantity_per_bulk": "" if qty_val is None else str(qty_val),
                "margin_percent": "" if margin_val is None else str(margin_val),
            }
        )
    return products_out, vendors


def _fetch_autocomplete_for_user(client, user_id: str) -> tuple[list[dict], list[str]]:
    """Fetch user's products and latest purchase log metadata for autocomplete."""
    if client is None:
        return [], []
    prod_rows = (
        client.table("products")
        .select("id, name, category_id, unit_type, is_weight_based, image_url")
        .eq("user_id", user_id)
        .execute()
    ).data or []
    log_rows = (
        client.table("purchase_logs")
        .select("product_id, vendor_name, bulk_format, quantity_per_bulk, margin_percent")
        .eq("user_id", user_id)
        .order("purchase_date", desc=True)
        .order("created_at", desc=True)
        .limit(300)
        .execute()
    ).data or []
    return _build_autocomplete_payload(prod_rows, log_rows)


def _load_admin_context(
    user_id: str,
    access_token: str | None = None,
    filter_date: str | None = None,
    filter_product: str | None = None,
    filter_vendor: str | None = None,
    error: str | None = None,
    message: str | None = None,
) -> dict:
    client = _get_authed_client(user_id, access_token=access_token)
    categories, logs = [], []
    autocomplete_products: list[dict] = []
    autocomplete_vendors: list[str] = []
    if client is not None:
        try:
            cat_res = (
                client.table("categories")
                .select("id, name")
                .eq("user_id", user_id)
                .order("name")
                .execute()
            )
            categories = cat_res.data or []

            prod_res = (
                client.table("products")
                .select("id, name, category_id, unit_type, is_weight_based, image_url")
                .eq("user_id", user_id)
                .execute()
            )
            prod_rows = prod_res.data or []
            prod_map = {p["id"]: p["name"] for p in prod_rows}

            prod_filter = (filter_product or "").strip().lower()
            matching_ids = [
                pid for pid, pname in prod_map.items() if not prod_filter or prod_filter in pname.lower()
            ]

            if not prod_filter or matching_ids:
                log_query = (
                    client.table("purchase_logs")
                    .select(
                        "purchase_date, id, product_id, vendor_name, bulk_format, "
                        "vendor_bulk_price, quantity_per_bulk, unit_cost_price, "
                        "margin_percent, selling_price_per_unit, previous_unit_price, price_trend"
                    )
                    .eq("user_id", user_id)
                )
                if prod_filter:
                    log_query = log_query.in_("product_id", matching_ids)
                if filter_date:
                    log_query = log_query.eq("purchase_date", filter_date)
                if filter_vendor:
                    log_query = log_query.ilike("vendor_name", f"%{filter_vendor.strip()}%")
                log_res = (
                    log_query.order("purchase_date", desc=True)
                    .order("created_at", desc=True)
                    .limit(100)
                    .execute()
                )

                for row in log_res.data or []:
                    pname = prod_map.get(row["product_id"], "Unknown")
                    logs.append({**row, "product_name": pname})
                logs = enrich_logs_with_previous(logs)
            if filter_date or filter_product or filter_vendor or len(logs) >= 100:
                autocomplete_products, autocomplete_vendors = _fetch_autocomplete_for_user(
                    client, user_id
                )
            else:
                autocomplete_products, autocomplete_vendors = _build_autocomplete_payload(
                    prod_rows, logs
                )
        except Exception as exc:
            logger.warning("Failed to load admin data: %s", exc)

    return {
        "active_page": "admin",
        "today": date.today().isoformat(),
        "current_user_id": user_id,
        "categories": categories,
        "logs": logs,
        "autocomplete_products": autocomplete_products,
        "autocomplete_vendors": autocomplete_vendors,
        "filter_date": filter_date or "",
        "filter_product": filter_product or "",
        "filter_vendor": filter_vendor or "",
        "error": error,
        "message": message,
    }


@router.get("/suggestions/products")
def suggest_products(request: Request, q: str = Query(default="", max_length=100)) -> JSONResponse:
    """Return matching products with latest log fields for admin autocomplete."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"products": []}, status_code=401)
    token = request.cookies.get(SESSION_COOKIE)
    client = get_supabase_client(use_service_role=True) or _get_authed_client(
        user["id"], access_token=token
    )
    query = q.strip().lower()
    try:
        products, _ = _fetch_autocomplete_for_user(client, user["id"])
        if query:
            products = [p for p in products if query in p["name"].lower()]
        return JSONResponse({"products": products[:100]})
    except Exception as exc:
        logger.warning("Product suggestion lookup failed: %s", exc)
        return JSONResponse({"products": []})


@router.get("/suggestions/vendors")
def suggest_vendors(request: Request, q: str = Query(default="", max_length=100)) -> JSONResponse:
    """Return matching vendor names when query has at least 3 characters."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"vendors": []}, status_code=401)
    query = q.strip().lower()
    if len(query) < 3:
        return JSONResponse({"vendors": []})
    token = request.cookies.get(SESSION_COOKIE)
    client = get_supabase_client(use_service_role=True) or _get_authed_client(
        user["id"], access_token=token
    )
    try:
        _, vendors = _fetch_autocomplete_for_user(client, user["id"])
        matches = [v for v in vendors if query in v.lower()]
        return JSONResponse({"vendors": matches[:50]})
    except Exception as exc:
        logger.warning("Vendor suggestion lookup failed: %s", exc)
        return JSONResponse({"vendors": []})


@router.get("", response_class=HTMLResponse)
def admin_page(
    request: Request,
    filter_date: str | None = Query(default=None),
    filter_product: str | None = Query(default=None, max_length=100),
    filter_vendor: str | None = Query(default=None, max_length=100),
):
    """Render the Admin page with purchase form, category manager, and filtered logs."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "admin"):
        return Response("Forbidden", status_code=403)

    ctx = _load_admin_context(
        user["id"],
        access_token=request.cookies.get(SESSION_COOKIE),
        filter_date=filter_date,
        filter_product=filter_product,
        filter_vendor=filter_vendor,
    )
    is_htmx = request.headers.get("HX-Request", "").lower() == "true"
    template_name = "partials/logs_table.html" if is_htmx else "admin.html"
    return templates.TemplateResponse(
        request, template_name, ctx, headers={"Vary": "HX-Request"}
    )


@router.get("/export")
def export_logs_csv(
    request: Request,
    filter_date: str | None = Query(default=None),
    filter_product: str | None = Query(default=None, max_length=100),
    filter_vendor: str | None = Query(default=None, max_length=100),
):
    """Export filtered purchase logs as a downloadable CSV file."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "admin"):
        return Response("Forbidden", status_code=403)

    ctx = _load_admin_context(
        user["id"],
        access_token=request.cookies.get(SESSION_COOKIE),
        filter_date=filter_date,
        filter_product=filter_product,
        filter_vendor=filter_vendor,
    )
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        ["Date", "Product", "Vendor", "Bulk Format", "Bulk Price", "Qty", "Unit Cost", "Margin %", "Selling Price", "Trend"]
    )
    for log in ctx["logs"]:
        writer.writerow(
            [
                log.get("purchase_date", ""),
                log.get("product_name", ""),
                log.get("vendor_name", ""),
                log.get("bulk_format", ""),
                log.get("vendor_bulk_price", ""),
                log.get("quantity_per_bulk", ""),
                log.get("unit_cost_price", ""),
                log.get("margin_percent", ""),
                log.get("selling_price_per_unit", ""),
                log.get("price_trend", ""),
            ]
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="shopprice_logs.csv"'},
    )


@router.post("/categories")
def add_category(
    request: Request,
    name: str = Form(...),
    csrf_token: str | None = Form(default=None),
):
    """Add a new product category."""
    verify_csrf_token(request, csrf_token)
    if _is_cross_site(request):
        return RedirectResponse(url="/admin", status_code=403)
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "admin"):
        return Response("Forbidden", status_code=403)

    clean_name = name.strip()
    token = request.cookies.get(SESSION_COOKIE)
    client = get_supabase_client(use_service_role=True) or _get_authed_client(
        user["id"], access_token=token
    )
    if client is not None and clean_name:
        try:
            active_store_id = getattr(request.state, "active_store_id", None) or None
            cat_payload = {"name": clean_name, "user_id": user["id"]}
            if active_store_id:
                cat_payload["store_id"] = active_store_id
            client.table("categories").insert(cat_payload).execute()
        except Exception as exc:
            logger.warning("Failed to add category: %s", exc)
            ctx = _load_admin_context(user["id"], access_token=token, error="Could not add category.")
            return templates.TemplateResponse(request, "admin.html", ctx, status_code=400)
    return RedirectResponse(url="/admin", status_code=303)


@router.post("/categories/{cat_id}/delete")
def delete_category(
    request: Request,
    cat_id: str,
    csrf_token: str | None = Form(default=None),
):
    """Delete a product category."""
    verify_csrf_token(request, csrf_token)
    if _is_cross_site(request):
        return RedirectResponse(url="/admin", status_code=403)
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "admin"):
        return Response("Forbidden", status_code=403)

    token = request.cookies.get(SESSION_COOKIE)
    client = get_supabase_client(use_service_role=True) or _get_authed_client(
        user["id"], access_token=token
    )
    if client is not None:
        try:
            client.table("categories").delete().eq("id", cat_id).eq("user_id", user["id"]).execute()
        except Exception as exc:
            logger.warning("Failed to delete category: %s", exc)
            ctx = _load_admin_context(user["id"], access_token=token, error="Could not delete category.")
            return templates.TemplateResponse(request, "admin.html", ctx, status_code=400)
    return RedirectResponse(url="/admin", status_code=303)


@router.post("/log")
def log_purchase(
    request: Request,
    purchase_date: str = Form(...),
    product_name: str = Form(...),
    category_id: str | None = Form(default=None),
    image_url: str | None = Form(default=""),
    vendor_name: str = Form(...),
    bulk_format: str = Form(...),
    vendor_bulk_price: str = Form(...),
    quantity_per_bulk: str | None = Form(default=None),
    num_sheets: str | None = Form(default=None),
    items_per_sheet: str | None = Form(default=None),
    unit_type: str = Form(default="kg"),
    margin_percent: str | None = Form(default=None),
    selling_price_per_unit: str | None = Form(default=None),
    price_mode: str = Form(default="margin"),
    product_image: UploadFile | None = File(default=None),
    csrf_token: str | None = Form(default=None),
):
    """Log a bulk vendor purchase and compute unit cost, margin, and price trend."""
    verify_csrf_token(request, csrf_token)
    if _is_cross_site(request):
        return RedirectResponse(url="/admin", status_code=403)
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "admin"):
        return Response("Forbidden", status_code=403)

    try:
        bulk_price = Decimal(vendor_bulk_price)
        if bulk_format in ("sheets", "box") and (num_sheets or items_per_sheet):
            if not (num_sheets and items_per_sheet):
                raise ValueError("Both package count and items per package are required.")
            sheets_int = int(num_sheets)
            per_sheet_int = int(items_per_sheet)
            if sheets_int <= 0 or per_sheet_int <= 0:
                raise ValueError("Package counts must be positive integers.")
            qty = Decimal(sheets_int * per_sheet_int)
        else:
            qty = Decimal(quantity_per_bulk or "0")
        unit_cost = calculate_unit_cost(bulk_price, qty)
        if price_mode == "selling" and selling_price_per_unit and unit_cost > 0:
            selling = Decimal(selling_price_per_unit)
            margin = calculate_margin_from_selling(unit_cost, selling)
        else:
            margin = Decimal(margin_percent or "0")
            selling = calculate_selling_from_margin(unit_cost, margin)
    except (InvalidOperation, ValueError) as exc:
        ctx = _load_admin_context(
            user["id"],
            access_token=request.cookies.get(SESSION_COOKIE),
            error=f"Invalid price or quantity: {exc}",
        )
        return templates.TemplateResponse(request, "admin.html", ctx, status_code=400)

    token = request.cookies.get(SESSION_COOKIE)
    client = get_supabase_client(use_service_role=True) or _get_authed_client(
        user["id"], access_token=token
    )
    if client is not None:
        try:
            if category_id:
                cat_check = (
                    client.table("categories")
                    .select("id")
                    .eq("id", category_id)
                    .eq("user_id", user["id"])
                    .limit(1)
                    .execute()
                )
                if not cat_check.data:
                    ctx = _load_admin_context(
                        user["id"], access_token=token, error="Selected category not found."
                    )
                    return templates.TemplateResponse(request, "admin.html", ctx, status_code=400)

            clean_prod = product_name.strip()
            all_prods = (
                client.table("products")
                .select("id, name, image_url")
                .eq("user_id", user["id"])
                .ilike("name", clean_prod)
                .limit(1)
                .execute()
            )
            matched = (all_prods.data or [None])[0]
            def _maybe_upload_image() -> str | None:
                if product_image and product_image.filename:
                    img_bytes = product_image.file.read()
                    if img_bytes:
                        return upload_product_image(
                            client, user["id"], img_bytes, product_image.content_type or ""
                        )
                return None

            if matched:
                product_id = matched["id"]
                has_existing_image = bool((matched.get("image_url") or "").strip())
                has_new_upload = bool(product_image and product_image.filename)
                form_img_url = (image_url or "").strip() or None
                if not has_existing_image and not has_new_upload and not form_img_url:
                    ctx = _load_admin_context(
                        user["id"],
                        access_token=token,
                        error="Please upload a product image before updating this product.",
                    )
                    return templates.TemplateResponse(request, "admin.html", ctx, status_code=400)
                update_payload: dict[str, object] = {}
                if has_new_upload or (not has_existing_image and form_img_url):
                    try:
                        new_url = _maybe_upload_image() or (form_img_url if not has_existing_image else None)
                    except ValueError as exc:
                        ctx = _load_admin_context(user["id"], access_token=token, error=str(exc))
                        return templates.TemplateResponse(
                            request, "admin.html", ctx, status_code=400
                        )
                    if not new_url:
                        ctx = _load_admin_context(
                            user["id"],
                            access_token=token,
                            error="Failed to save the product image. Please try a JPG, PNG, or WEBP image under 2 MB.",
                        )
                        return templates.TemplateResponse(request, "admin.html", ctx, status_code=400)
                    update_payload["image_url"] = new_url
                if category_id:
                    update_payload["category_id"] = category_id
                if update_payload:
                    client.table("products").update(update_payload).eq(
                        "id", product_id
                    ).eq("user_id", user["id"]).execute()
            else:
                uploaded_url = (image_url or "").strip() or None
                try:
                    new_url = _maybe_upload_image()
                    if new_url:
                        uploaded_url = new_url
                except ValueError as exc:
                    ctx = _load_admin_context(user["id"], access_token=token, error=str(exc))
                    return templates.TemplateResponse(
                        request, "admin.html", ctx, status_code=400
                    )
                active_store_id = getattr(request.state, "active_store_id", None) or None
                prod_payload = {
                    "name": clean_prod,
                    "category_id": category_id or None,
                    "image_url": uploaded_url,
                    "unit_type": unit_type.strip() or "kg",
                    "is_weight_based": unit_type in ("kg", "g", "L", "ml"),
                    "user_id": user["id"],
                }
                if active_store_id:
                    prod_payload["store_id"] = active_store_id
                prod_insert = client.table("products").insert(prod_payload).execute()
                product_id = prod_insert.data[0]["id"]

            prev_res = (
                client.table("purchase_logs")
                .select("unit_cost_price")
                .eq("product_id", product_id)
                .eq("user_id", user["id"])
                .order("purchase_date", desc=True)
                .limit(1)
                .execute()
            )
            prev_price = (
                Decimal(str(prev_res.data[0]["unit_cost_price"])) if prev_res.data else None
            )
            trend = determine_price_trend(unit_cost, prev_price)

            active_store_id = getattr(request.state, "active_store_id", None) or None
            log_payload = {
                "purchase_date": purchase_date,
                "product_id": product_id,
                "vendor_name": vendor_name.strip(),
                "bulk_format": bulk_format,
                "vendor_bulk_price": str(bulk_price),
                "quantity_per_bulk": str(qty),
                "unit_cost_price": str(unit_cost),
                "margin_percent": float(margin),
                "selling_price_per_unit": str(selling),
                "previous_unit_price": str(prev_price) if prev_price is not None else None,
                "price_trend": trend,
                "user_id": user["id"],
            }
            if active_store_id:
                log_payload["store_id"] = active_store_id
            client.table("purchase_logs").insert(log_payload).execute()
        except Exception as exc:
            logger.warning("Failed to log purchase: %s", exc)
            ctx = _load_admin_context(
                user["id"], access_token=token, error="Failed to save purchase log. Please try again."
            )
            return templates.TemplateResponse(request, "admin.html", ctx, status_code=500)

    return RedirectResponse(url="/admin", status_code=303)



@router.get("/archived", response_class=HTMLResponse)
def archived_products_page(request: Request):
    """Render archived products removed from Home (owner/manager only)."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "admin"):
        return Response("Forbidden", status_code=403)
    token = request.cookies.get(SESSION_COOKIE)
    client = _get_authed_client(user["id"], access_token=token)
    archived: list[dict] = []
    if client is not None:
        try:
            archived = (
                client.table("products")
                .select("id, name, unit_type")
                .eq("is_active", False)
                .order("name")
                .execute()
            ).data or []
        except Exception as exc:
            logger.warning("Failed to load archived products: %s", exc)
    return templates.TemplateResponse(
        request,
        "archived.html",
        {"active_page": "admin", "archived_products": archived},
    )


@router.post("/products/{product_id}/archive")
def archive_product(
    request: Request,
    product_id: str,
    csrf_token: str | None = Form(default=None),
):
    """Hide product from Home page while preserving all purchase_logs."""
    verify_csrf_token(request, csrf_token)
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "admin"):
        return Response("Forbidden", status_code=403)
    client = _get_authed_client(user["id"], access_token=request.cookies.get(SESSION_COOKIE))
    if client is not None:
        try:
            client.table("products").update({"is_active": False}).eq("id", product_id).execute()
        except Exception as exc:
            logger.warning("Failed to archive product: %s", exc)
    return RedirectResponse(url="/", status_code=303)


@router.post("/products/{product_id}/restore")
def restore_product(
    request: Request,
    product_id: str,
    csrf_token: str | None = Form(default=None),
):
    """Restore an archived product back to the Home page."""
    verify_csrf_token(request, csrf_token)
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "admin"):
        return Response("Forbidden", status_code=403)
    client = _get_authed_client(user["id"], access_token=request.cookies.get(SESSION_COOKIE))
    if client is not None:
        try:
            client.table("products").update({"is_active": True}).eq("id", product_id).execute()
        except Exception as exc:
            logger.warning("Failed to restore product: %s", exc)
    return RedirectResponse(url="/admin/archived", status_code=303)
