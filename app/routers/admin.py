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


def _load_admin_context(
    user_id: str,
    access_token: str | None = None,
    filter_date: str | None = None,
    filter_product: str | None = None,
    filter_vendor: str | None = None,
    error: str | None = None,
) -> dict:
    client = _get_authed_client(user_id, access_token=access_token)
    categories, logs = [], []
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
                .select("id, name, unit_type")
                .eq("user_id", user_id)
                .execute()
            )
            prod_map = {p["id"]: p["name"] for p in (prod_res.data or [])}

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
        except Exception as exc:
            logger.warning("Failed to load admin data: %s", exc)

    return {
        "active_page": "admin",
        "today": date.today().isoformat(),
        "categories": categories,
        "logs": logs,
        "filter_date": filter_date or "",
        "filter_product": filter_product or "",
        "filter_vendor": filter_vendor or "",
        "error": error,
    }


@router.get("/suggestions/products")
def suggest_products(request: Request, q: str = Query(default="")) -> JSONResponse:
    """Return matching products with latest log fields for admin autocomplete."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"products": []}, status_code=401)
    token = request.cookies.get(SESSION_COOKIE)
    client = _get_authed_client(user["id"], access_token=token)
    if client is None:
        return JSONResponse({"products": []})
    query = q.strip().lower()
    try:
        # An embedded limit applies to each product, even when other products
        # have enough recent purchases to fill an entire API page on their own.
        prods = []
        offset = 0
        while True:
            page = (
                client.table("products")
                .select(
                    "id, name, category_id, unit_type, image_url, "
                    "purchase_logs(vendor_name, bulk_format, quantity_per_bulk, margin_percent)"
                )
                .eq("user_id", user["id"])
                .eq("purchase_logs.user_id", user["id"])
                .order("id")
                .order("purchase_date", desc=True, foreign_table="purchase_logs")
                .order("created_at", desc=True, foreign_table="purchase_logs")
                .order("id", desc=True, foreign_table="purchase_logs")
                .limit(1, foreign_table="purchase_logs")
                .range(offset, offset + 499)
                .execute()
            ).data or []
            if not page:
                break
            prods.extend(p for p in page if query in (p.get("name") or "").lower())
            offset += len(page)

        results = []
        for p in prods:
            log = next(iter(p.get("purchase_logs") or []), {})
            margin = log.get("margin_percent")
            results.append(
                {
                    "name": p["name"],
                    "category_id": p.get("category_id") or "",
                    "unit_type": p.get("unit_type") or "kg",
                    "has_image": bool((p.get("image_url") or "").strip()),
                    "vendor_name": log.get("vendor_name") or "",
                    "bulk_format": log.get("bulk_format") or "bag",
                    "quantity_per_bulk": str(log.get("quantity_per_bulk") or ""),
                    "margin_percent": str(margin) if margin is not None else "",
                }
            )
        return JSONResponse({"products": results})
    except Exception as exc:
        logger.warning("Product suggestion lookup failed: %s", exc)
        return JSONResponse({"products": []})


@router.get("/suggestions/vendors")
def suggest_vendors(request: Request, q: str = Query(default="")) -> JSONResponse:
    """Return matching vendor names when query has at least 3 characters."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"vendors": []}, status_code=401)
    query = q.strip().lower()
    if len(query) < 3:
        return JSONResponse({"vendors": []})
    token = request.cookies.get(SESSION_COOKIE)
    client = _get_authed_client(user["id"], access_token=token)
    if client is None:
        return JSONResponse({"vendors": []})
    try:
        rows = (
            client.table("purchase_logs")
            .select("vendor_name")
            .eq("user_id", user["id"])
            .limit(200)
            .execute()
        ).data or []
        seen: set[str] = set()
        vendors: list[str] = []
        for row in rows:
            v = (row.get("vendor_name") or "").strip()
            if v and query in v.lower() and v.lower() not in seen:
                seen.add(v.lower())
                vendors.append(v)
        return JSONResponse({"vendors": vendors[:15]})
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

    ctx = _load_admin_context(
        user["id"],
        access_token=request.cookies.get(SESSION_COOKIE),
        filter_date=filter_date,
        filter_product=filter_product,
        filter_vendor=filter_vendor,
    )
    return templates.TemplateResponse(request, "admin.html", ctx)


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

    clean_name = name.strip()
    token = request.cookies.get(SESSION_COOKIE)
    client = _get_authed_client(user["id"], access_token=token)
    if client is not None and clean_name:
        try:
            client.table("categories").insert({"name": clean_name, "user_id": user["id"]}).execute()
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

    token = request.cookies.get(SESSION_COOKIE)
    client = _get_authed_client(user["id"], access_token=token)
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
    client = _get_authed_client(user["id"], access_token=token)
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
                .execute()
            )
            matched = next(
                (p for p in (all_prods.data or []) if p["name"].strip().lower() == clean_prod.lower()),
                None,
            )
            if matched:
                product_id = matched["id"]
                has_existing_image = bool((matched.get("image_url") or "").strip())
                has_new_upload = bool(product_image and product_image.filename)
                has_form_url = bool((image_url or "").strip())
                if not has_existing_image and not has_new_upload and not has_form_url:
                    ctx = _load_admin_context(
                        user["id"],
                        access_token=token,
                        error="Please upload a product image before updating this product.",
                    )
                    return templates.TemplateResponse(request, "admin.html", ctx, status_code=400)
                if not has_existing_image and has_new_upload:
                    img_bytes = product_image.file.read()
                    if img_bytes:
                        try:
                            new_url = upload_product_image(
                                client, user["id"], img_bytes, product_image.content_type or ""
                            )
                        except ValueError as exc:
                            ctx = _load_admin_context(
                                user["id"], access_token=token, error=str(exc)
                            )
                            return templates.TemplateResponse(
                                request, "admin.html", ctx, status_code=400
                            )
                        if new_url:
                            client.table("products").update({"image_url": new_url}).eq(
                                "id", product_id
                            ).eq("user_id", user["id"]).execute()
            else:
                uploaded_url = (image_url or "").strip() or None
                if product_image and product_image.filename:
                    img_bytes = product_image.file.read()
                    if img_bytes:
                        try:
                            new_url = upload_product_image(
                                client, user["id"], img_bytes, product_image.content_type or ""
                            )
                        except ValueError as exc:
                            ctx = _load_admin_context(
                                user["id"], access_token=token, error=str(exc)
                            )
                            return templates.TemplateResponse(
                                request, "admin.html", ctx, status_code=400
                            )
                        if new_url:
                            uploaded_url = new_url
                prod_insert = (
                    client.table("products")
                    .insert(
                        {
                            "name": clean_prod,
                            "category_id": category_id or None,
                            "image_url": uploaded_url,
                            "unit_type": unit_type.strip() or "kg",
                            "is_weight_based": unit_type in ("kg", "g", "L", "ml"),
                            "user_id": user["id"],
                        }
                    )
                    .execute()
                )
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

            client.table("purchase_logs").insert(
                {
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
            ).execute()
        except Exception as exc:
            logger.warning("Failed to log purchase: %s", exc)
            ctx = _load_admin_context(
                user["id"], access_token=token, error="Failed to save purchase log. Please try again."
            )
            return templates.TemplateResponse(request, "admin.html", ctx, status_code=500)

    return RedirectResponse(url="/admin", status_code=303)
