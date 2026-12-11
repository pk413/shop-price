"""Tests for Issue #11: PWA resilience, offline fallback & retry helper."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.retry import with_retry

client = TestClient(app)


def test_with_retry_succeeds_after_transient_error():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 2:
            raise TimeoutError("transient")
        return "ok"

    assert with_retry(flaky, retries=2, delay_sec=0) == "ok"
    assert calls["n"] == 2


def test_with_retry_raises_after_exhausting_retries():
    def always_fail():
        raise ConnectionError("down")

    with pytest.raises(ConnectionError):
        with_retry(always_fail, retries=1, delay_sec=0)


def test_offline_and_sw_available():
    assert client.get("/offline").status_code == 200
    sw = client.get("/static/sw.js")
    assert sw.status_code == 200
    assert "/offline" in sw.text
