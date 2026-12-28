"""Supabase client initialization."""


from app.config import get_settings
from supabase import Client, create_client


def _is_placeholder(value: str) -> bool:
    return not value or value.startswith(("paste-your-", "your-"))


def get_supabase_client(
    use_service_role: bool = False, access_token: str | None = None
) -> Client | None:
    """Return a configured Supabase client, or None if credentials are not set."""
    settings = get_settings()
    key = settings.supabase_service_role_key if use_service_role else settings.supabase_anon_key
    if _is_placeholder(settings.supabase_url) or _is_placeholder(key):
        return None
    client = create_client(settings.supabase_url, key)
    if access_token and not use_service_role:
        client.postgrest.auth(access_token)
        client.postgrest.session.headers["authorization"] = f"Bearer {access_token}"
        if hasattr(client.storage, "_headers"):
            client.storage._headers["authorization"] = f"Bearer {access_token}"
        if hasattr(client.storage, "_client"):
            client.storage._client.headers["authorization"] = f"Bearer {access_token}"
    return client
