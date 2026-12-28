"""Multi-company, multi-store, and role-based access control (RBAC) helpers."""

import time

from fastapi import Request

STORE_COOKIE = "shopprice_store_id"
_STORES_CACHE_TTL = 60.0
_STORES_CACHE: dict[str, tuple[float, list[dict]]] = {}


def invalidate_user_stores_cache(user_id: str | None = None) -> None:
    """Clear cached store memberships for one user or all users."""
    if user_id:
        _STORES_CACHE.pop(user_id, None)
    else:
        _STORES_CACHE.clear()

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "owner": {"home", "admin", "metrics", "manage_stores"},
    "manager": {"home", "admin", "metrics"},
    "cashier": {"home"},
}


def has_permission(role: str, permission: str) -> bool:
    """Return True if the given role grants the requested permission."""
    return permission in ROLE_PERMISSIONS.get((role or "").lower(), set())


def get_request_role(request: Request) -> str:
    """Return the active role for the current request (defaults to 'owner' for legacy single-user)."""
    return getattr(request.state, "role", "owner") or "owner"


def get_user_stores(client, user_id: str) -> list[dict]:
    """Return stores the user belongs to (cached 60s; empty list if migration 003 not applied)."""
    if client is None or not user_id:
        return []
    now = time.monotonic()
    cached = _STORES_CACHE.get(user_id)
    if cached and (now - cached[0]) < _STORES_CACHE_TTL:
        return cached[1]
    try:
        rows = (
            client.table("store_memberships")
            .select("store_id, role")
            .eq("user_id", user_id)
            .execute()
        ).data or []
        store_ids = [r["store_id"] for r in rows if r.get("store_id")]
        if not store_ids:
            _STORES_CACHE[user_id] = (now, [])
            return []
        store_rows = (
            client.table("stores")
            .select("id, name, company_id")
            .in_("id", store_ids)
            .execute()
        ).data or []
        name_map = {s["id"]: s.get("name") or "Store" for s in store_rows}
        result = [
            {
                "id": sid,
                "name": name_map.get(sid, "Store"),
                "role": r.get("role") or "owner",
            }
            for r in rows
            if (sid := r.get("store_id"))
        ]
        _STORES_CACHE[user_id] = (now, result)
        return result
    except Exception:
        return []


def build_staff_email(username: str, role: str, store_name: str, domain: str) -> str:
    """Build standardized staff login email: {username}_{role}@{storename}.{domain}."""
    import re

    user_slug = re.sub(r"[^a-z0-9._-]", "", (username or "").strip().lower())
    role_slug = (role or "").strip().lower()
    store_slug = re.sub(r"[^a-z0-9-]", "", (store_name or "").strip().lower())
    domain_slug = re.sub(r"[^a-z0-9.-]", "", (domain or "").strip().lstrip(".").lower())

    if not user_slug or not store_slug or "." not in domain_slug:
        raise ValueError("Provide a valid username, store name, and domain (e.g. pk.in).")
    if role_slug not in ROLE_PERMISSIONS:
        raise ValueError("Role must be owner, manager, or cashier.")
    return f"{user_slug}_{role_slug}@{store_slug}.{domain_slug}"
