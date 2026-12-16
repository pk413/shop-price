"""Profile router: company, store switcher, team user creation, and role management."""

import logging
from pathlib import Path

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from app.config import get_settings
from app.db import get_supabase_client
from app.rbac import (
    STORE_COOKIE,
    build_staff_email,
    get_request_role,
    get_user_stores,
    has_permission,
)
from app.routers.auth import SESSION_COOKIE, get_current_user
from app.security import verify_csrf_token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/profile")
BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def _authed_client(token: str | None):
    return get_supabase_client(use_service_role=False, access_token=token)


def _clean_staff_name(staff_email: str, role: str) -> str:
    local = (staff_email or "").split("@")[0]
    suffix = f"_{(role or '').lower()}"
    if suffix != "_" and local.lower().endswith(suffix):
        return local[: -len(suffix)]
    return local


def _fetch_staff(client, role: str) -> list[dict]:
    if client is None or role != "owner":
        return []
    try:
        rows = client.rpc("get_store_staff", {}).execute().data or []
        return [
            {**r, "display_name": _clean_staff_name(r.get("staff_email", ""), r.get("role", ""))}
            for r in rows
        ]
    except Exception as exc:
        logger.warning("Failed to fetch staff list: %s", exc)
        return []


def _fetch_companies(client, role: str) -> list[dict]:
    if client is None or role != "owner":
        return []
    try:
        return client.table("companies").select("id, name").order("name").execute().data or []
    except Exception as exc:
        logger.warning("Failed to fetch companies: %s", exc)
        return []


def _owner_domain(user: dict) -> str:
    email = user.get("email") or ""
    return email.split("@", 1)[1].strip().lower() if "@" in email else ""


def _profile_ctx(request: Request, user: dict, token: str | None, error: str | None = None, message: str | None = None) -> dict:
    client = _authed_client(token)
    role = get_request_role(request)
    return {
        "active_page": "profile",
        "user": user,
        "owner_domain": _owner_domain(user),
        "companies": _fetch_companies(client, role),
        "staff": _fetch_staff(client, role),
        "error": error,
        "message": message,
    }


@router.get("", response_class=HTMLResponse)
def profile_page(request: Request):
    """Render Profile, Company/Store Switcher, Team Users, Staff Access, and Password page."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    token = request.cookies.get(SESSION_COOKIE)
    return templates.TemplateResponse(request, "profile.html", _profile_ctx(request, user, token))


@router.post("/companies")
def profile_create_company(
    request: Request,
    company_name: str = Form(...),
    csrf_token: str | None = Form(default=None),
):
    """Create a company owned by the current user."""
    verify_csrf_token(request, csrf_token)
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "manage_stores"):
        return Response("Forbidden", status_code=403)
    token = request.cookies.get(SESSION_COOKIE)
    client = _authed_client(token)
    if client is not None and company_name.strip():
        try:
            client.table("companies").insert(
                {"name": company_name.strip(), "created_by": user["id"]},
                returning="minimal",
            ).execute()
        except Exception as exc:
            logger.warning("Failed to create company: %s", exc)
            return templates.TemplateResponse(
                request,
                "profile.html",
                _profile_ctx(request, user, token, error="Could not create company. Please try again."),
                status_code=400,
            )
    return RedirectResponse(url="/profile", status_code=303)


@router.post("/stores")
def profile_create_store(
    request: Request,
    company_id: str | None = Form(default=None),
    company_name: str | None = Form(default=None),
    store_name: str = Form(...),
    csrf_token: str | None = Form(default=None),
):
    """Create a store under an existing company (or new company) and owner membership."""
    verify_csrf_token(request, csrf_token)
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "manage_stores"):
        return Response("Forbidden", status_code=403)
    token = request.cookies.get(SESSION_COOKIE)
    client = _authed_client(token)
    created_store_id: str | None = None
    if client is not None and store_name.strip():
        try:
            if company_id and company_id.strip():
                rpc_res = client.rpc(
                    "create_store_for_company",
                    {"p_company_id": company_id.strip(), "p_store_name": store_name.strip()},
                ).execute()
            elif company_name and company_name.strip():
                rpc_res = client.rpc(
                    "create_company_and_store",
                    {"p_company_name": company_name.strip(), "p_store_name": store_name.strip()},
                ).execute()
            else:
                raise ValueError("Please create or select a company first.")
            created_store_id = str(rpc_res.data) if rpc_res.data else None
        except Exception as exc:
            logger.warning("Failed to create store: %s", exc)
            return templates.TemplateResponse(
                request,
                "profile.html",
                _profile_ctx(request, user, token, error="Could not create store. Please try again."),
                status_code=400,
            )
    res = RedirectResponse(url="/profile", status_code=303)
    if created_store_id:
        settings = get_settings()
        res.set_cookie(
            key=STORE_COOKIE,
            value=created_store_id,
            httponly=True,
            samesite="lax",
            secure=settings.app_env == "production",
            path="/",
        )
    return res


@router.post("/users")
def profile_create_user(
    request: Request,
    store_id: str = Form(...),
    username: str = Form(...),
    role: str = Form(...),
    domain: str = Form(...),
    default_password: str = Form(...),
    csrf_token: str | None = Form(default=None),
):
    """Create a staff account formatted as {username}_{role}@{storename}.{domain} and assign its role."""
    verify_csrf_token(request, csrf_token)
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "manage_stores"):
        return Response("Forbidden", status_code=403)
    token = request.cookies.get(SESSION_COOKIE)
    client = _authed_client(token)
    if (
        len(default_password) < 8
        or not any(c.isalpha() for c in default_password)
        or not any(c.isdigit() for c in default_password)
    ):
        return templates.TemplateResponse(
            request,
            "profile.html",
            _profile_ctx(request, user, token, error="Default password must be at least 8 characters and include a letter and a number."),
            status_code=400,
        )
    if client is None:
        return templates.TemplateResponse(
            request,
            "profile.html",
            _profile_ctx(request, user, token, error="Database unavailable."),
            status_code=500,
        )
    try:
        st_rows = (
            client.table("stores")
            .select("id, name, company_id")
            .eq("id", store_id.strip())
            .limit(1)
            .execute()
        ).data
        if not st_rows:
            raise ValueError("Selected store not found.")
        store = st_rows[0]
        effective_domain = _owner_domain(user) or domain
        staff_email = build_staff_email(username, role, store["name"], effective_domain)
        clean_role = role.strip().lower()

        service_client = get_supabase_client(use_service_role=True)
        if service_client is not None:
            created = service_client.auth.admin.create_user(
                {"email": staff_email, "password": default_password, "email_confirm": True}
            )
            new_user_id = created.user.id if created and created.user else None
        else:
            from supabase import create_client

            settings = get_settings()
            temp_client = create_client(settings.supabase_url, settings.supabase_anon_key)
            signed = temp_client.auth.sign_up({"email": staff_email, "password": default_password})
            new_user_id = signed.user.id if signed and signed.user else None

        if not new_user_id:
            raise ValueError("Could not create auth user.")

        client.table("store_memberships").insert(
            {
                "user_id": new_user_id,
                "company_id": store["company_id"],
                "store_id": store["id"],
                "role": clean_role,
            },
            returning="minimal",
        ).execute()
        request.state.stores = get_user_stores(client, user["id"])
    except ValueError as exc:
        return templates.TemplateResponse(
            request, "profile.html", _profile_ctx(request, user, token, error=str(exc)), status_code=400
        )
    except Exception as exc:
        logger.warning("Failed to create team user: %s", exc)
        return templates.TemplateResponse(
            request, "profile.html", _profile_ctx(request, user, token, error=f"Could not create user: {exc}"), status_code=400
        )
    return templates.TemplateResponse(
        request,
        "profile.html",
        _profile_ctx(
            request,
            user,
            token,
            message=(
                f"Team user created! Login: {staff_email} | Default Password: {default_password} "
                f"(Role: {clean_role}). Share these credentials so they can change their password after signing in."
            ),
        ),
    )


@router.post("/memberships/{membership_id}/role")
def profile_update_member_role(
    request: Request,
    membership_id: str,
    role: str = Form(...),
    csrf_token: str | None = Form(default=None),
):
    """Update a staff member's store role."""
    verify_csrf_token(request, csrf_token)
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "manage_stores"):
        return Response("Forbidden", status_code=403)
    clean_role = role.strip().lower()
    if clean_role not in ("owner", "manager", "cashier"):
        return RedirectResponse(url="/profile", status_code=303)
    client = _authed_client(request.cookies.get(SESSION_COOKIE))
    if client is not None:
        try:
            client.table("store_memberships").update({"role": clean_role}).eq("id", membership_id).execute()
        except Exception as exc:
            logger.warning("Failed to update staff role: %s", exc)
    return RedirectResponse(url="/profile", status_code=303)


@router.post("/memberships/{membership_id}/revoke")
def profile_revoke_member(
    request: Request,
    membership_id: str,
    csrf_token: str | None = Form(default=None),
):
    """Revoke a staff member's access from the store."""
    verify_csrf_token(request, csrf_token)
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=303)
    if not has_permission(get_request_role(request), "manage_stores"):
        return Response("Forbidden", status_code=403)
    client = _authed_client(request.cookies.get(SESSION_COOKIE))
    if client is not None:
        try:
            client.table("store_memberships").delete().eq("id", membership_id).execute()
        except Exception as exc:
            logger.warning("Failed to revoke staff access: %s", exc)
    return RedirectResponse(url="/profile", status_code=303)
