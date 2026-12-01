"""Playwright E2E & PWA verification tests for ShopPrice."""

import subprocess
import sys
import time
import urllib.request

import pytest

playwright = pytest.importorskip("playwright.sync_api")


@pytest.fixture(scope="module")
def live_server():
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8765"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(30):
        try:
            with urllib.request.urlopen("http://127.0.0.1:8765/health") as resp:
                if resp.status == 200:
                    break
        except Exception:
            time.sleep(0.3)
    yield "http://127.0.0.1:8765"
    proc.terminate()
    proc.wait(timeout=5)


def test_home_and_pwa_manifest_e2e(live_server):
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(live_server)
        assert "ShopPrice" in page.title()
        manifest_href = page.locator('link[rel="manifest"]').get_attribute("href")
        assert manifest_href == "/static/manifest.json"
        browser.close()
