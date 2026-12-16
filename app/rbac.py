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
