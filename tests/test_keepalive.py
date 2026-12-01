"""Tests for Issue #2: Supabase keep-alive service."""

from app.services.keepalive import ping_supabase


def test_ping_supabase_returns_bool():
    result = ping_supabase()
    assert isinstance(result, bool)
