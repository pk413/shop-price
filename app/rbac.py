"""Multi-company, multi-store, and role-based access control (RBAC) helpers."""

from fastapi import Request

STORE_COOKIE = "shopprice_store_id"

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
    """Return stores the user belongs to (empty list if migration 003 not applied)."""
    if client is None or not user_id:
        return []
    try:
        rows = (
            client.table("store_memberships")
            .select("store_id, role, stores(id, name)")
            .eq("user_id", user_id)
            .execute()
        ).data or []
        stores = []
        for row in rows:
            st = row.get("stores") or {}
            sid = row.get("store_id") or st.get("id")
            if sid:
                stores.append(
                    {
                        "id": sid,
                        "name": st.get("name") or "Store",
                        "role": row.get("role") or "owner",
                    }
                )
        return stores
    except Exception:
        return []
