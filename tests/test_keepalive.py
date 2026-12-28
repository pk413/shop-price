"""Tests for Issue #45: 6h throttled Supabase keep-alive & GET|HEAD /health."""

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from app.main import app
from app.services import keepalive

client = TestClient(app)


def test_ping_supabase_returns_bool():
    result = keepalive.ping_supabase()
    assert isinstance(result, bool)


def test_ping_supabase_throttled_6h():
    keepalive._LAST_PING_TS = None
    mock_client = MagicMock()
    with patch("app.services.keepalive.get_supabase_client", return_value=mock_client):
        assert keepalive.ping_supabase_throttled(now=0.0) is True
        assert keepalive.ping_supabase_throttled(now=600.0) is False
        assert keepalive.ping_supabase_throttled(now=21601.0) is True
    assert mock_client.table.call_count == 2


def test_health_get_and_head():
    with patch("app.main.ping_supabase_throttled", return_value=False):
        get_res = client.get("/health")
        assert get_res.status_code == 200
        assert get_res.json()["status"] == "ok"
        assert "set-cookie" not in get_res.headers
        assert "content-security-policy" not in get_res.headers

        head_res = client.head("/health")
        assert head_res.status_code == 200
        assert head_res.text == ""
        assert "set-cookie" not in head_res.headers
        assert "content-security-policy" not in head_res.headers
