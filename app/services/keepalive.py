"""Lightweight Supabase keep-alive scheduler to prevent project sleep."""

import logging

from apscheduler.schedulers.asyncio import AsyncIOScheduler

from app.config import get_settings
from app.db import get_supabase_client

logger = logging.getLogger(__name__)
scheduler = AsyncIOScheduler()


def ping_supabase() -> bool:
    """Execute a lightweight query against Supabase to keep it active."""
    client = get_supabase_client(use_service_role=False)
    if client is None:
        logger.debug("Supabase not configured; skipping keep-alive ping.")
        return False
    try:
        client.table("categories").select("id").limit(1).execute()
        logger.debug("Supabase keep-alive ping succeeded.")
        return True
    except Exception as exc:
        logger.warning("Supabase keep-alive ping failed: %s", exc)
        return False


def start_keepalive() -> None:
    """Start the periodic keep-alive job if not already running."""
    settings = get_settings()
    if not scheduler.running:
        scheduler.add_job(
            ping_supabase,
            "interval",
            minutes=settings.keepalive_interval_minutes,
            id="supabase_keepalive",
            replace_existing=True,
        )
        scheduler.start()


def stop_keepalive() -> None:
    """Shut down the keep-alive scheduler cleanly."""
    if scheduler.running:
        scheduler.shutdown(wait=False)
