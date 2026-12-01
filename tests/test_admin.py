"""Tests for Issue #6: Admin page auth protection, category management & purchase logging."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_admin_redirects_when_unauthenticated():
    res = client.get("/admin", follow_redirects=False)
    assert res.status_code == 303
    assert res.headers["location"] == "/login"


def test_admin_renders_for_authenticated_user():
    mock_client = MagicMock()
    mock_client.table.return_value.select.return_value.eq.return_value.order.return_value.execute.return_value = SimpleNamespace(data=[])
    mock_client.table.return_value.select.return_value.eq.return_value.execute.return_value = SimpleNamespace(data=[])
    mock_client.table.return_value.select.return_value.eq.return_value.order.return_value.limit.return_value.execute.return_value = SimpleNamespace(data=[])

    with patch("app.routers.admin.get_current_user", return_value={"id": "u1", "email": "owner@shop.com"}), \
         patch("app.routers.admin._get_authed_client", return_value=mock_client):
        res = client.get("/admin")
    assert res.status_code == 200
    assert "Log Vendor Purchase" in res.text
    assert "Purchase Logs" in res.text
    assert "Product Classification" in res.text
    assert "Number of Sheets Purchased" in res.text
    assert "Bidirectional Margin" in res.text
    assert "Save Product Data" in res.text
