"""Lightweight 6-hour throttled Supabase keep-alive for /health probes."""

import logging
import threading
import time

from app.db import get_supabase_client

logger = logging.getLogger(__name__)
THROTTLE_SECONDS = 21600  # 6 hours
_LOCK = threading.Lock()
_LAST_PING_TS: float | None = None


def ping_supabase() -> bool:
    """Execute a lightweight query against Supabase to keep it active."""
    try:
        client = get_supabase_client(use_service_role=False)
        if client is None:
            logger.debug("Supabase not configured; skipping keep-alive ping.")
            return False
        client.table("categories").select("id").limit(1).execute()
        logger.debug("Supabase keep-alive ping succeeded.")
        return True
    except Exception as exc:
        logger.warning("Supabase keep-alive ping failed: %s", exc)
        return False


def ping_supabase_throttled(now: float | None = None) -> bool:
    """Ping Supabase at most once every 6 hours (21,600s) on /health requests."""
    global _LAST_PING_TS
    current = time.monotonic() if now is None else now
    with _LOCK:
        if _LAST_PING_TS is not None and (current - _LAST_PING_TS) < THROTTLE_SECONDS:
            return False
        _LAST_PING_TS = current
    return ping_supabase()
