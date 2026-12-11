"""Playwright E2E & PWA verification tests for ShopPrice."""

import socket
import subprocess
import sys
import time
import urllib.request
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app

playwright = pytest.importorskip("playwright.sync_api")


def _get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def live_server():
    port = _get_free_port()
    url = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        ready = False
        for _ in range(30):
            if proc.poll() is not None:
                pytest.fail(f"Server exited prematurely with code {proc.returncode}")
            try:
                with urllib.request.urlopen(f"{url}/health", timeout=1) as resp:
                    if resp.status == 200:
                        ready = True
                        break
            except Exception:
                time.sleep(0.3)
        if not ready:
            pytest.fail("Server failed to become ready within timeout")
        yield url
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()


def test_home_and_pwa_manifest_e2e(live_server):
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(live_server)
        assert "ShopPrice" in page.title()
        manifest_href = page.locator('link[rel="manifest"]').get_attribute("href")
        assert manifest_href == "/static/manifest.json"
        browser.close()


def test_admin_autocomplete_ignores_stale_responses_and_autofills(live_server):
    with patch("app.routers.admin.get_current_user", return_value={"id": "u1"}), \
         patch("app.routers.admin._get_authed_client", return_value=None):
        admin_html = TestClient(app).get("/admin").text

    def product(name, vendor=""):
        return {"name": name, "vendor_name": vendor, "bulk_format": "box", "has_image": True}

    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(service_workers="block")
        page.route(f"{live_server}/admin", lambda route: route.fulfill(
            content_type="text/html", body=admin_html,
        ))
        page.route("https://**/*", lambda route: route.abort())
        page.add_init_script("""
            const fetchOriginal = window.fetch;
            const pending = new Map();
            window.fetch = (url, ...args) => {
              if (!url.startsWith("/admin/suggestions/products?")) {
                return fetchOriginal(url, ...args);
              }
              const q = new URL(url, location.href).searchParams.get("q");
              return new Promise(resolve => pending.set(q, resolve));
            };
            window.respond = async ([q, products]) => {
              pending.get(q)({ok: true, json: () => Promise.resolve({products})});
              // Let the app process the response before checking DOM state.
              await new Promise(resolve => requestAnimationFrame(resolve));
            };
        """)
        page.goto(f"{live_server}/admin")
        name = page.locator("#product_name")
        vendor = page.locator("#vendor_name")
        dropdown = page.locator("#product-dropdown")
        options = dropdown.get_by_role("button")

        name.fill("So")
        name.fill("To")
        page.evaluate("respond", ["To", [product("Toor Dal", "Dal Supply")]])
        page.evaluate("respond", ["So", [product("Soap")]])
        page.evaluate("respond", ["", [product("Old Preload")]])
        playwright.expect(options).to_have_text(["Toor Dal"])

        name.fill("Toor Dal")
        playwright.expect(vendor).to_have_value("Dal Supply")
        playwright.expect(page.locator("#bulk_format")).to_have_value("box")
        playwright.expect(dropdown).to_be_hidden()

        name.fill("Soap")
        page.evaluate("respond", ["Soap", [product("Soap", "Soap Supply")]])
        playwright.expect(vendor).to_have_value("Soap Supply")

        name.fill("To")
        page.evaluate("respond", ["To", [product("Toor Dal", "Dal Supply")]])
        name.fill("Too")
        dropdown.get_by_role("button", name="Toor Dal").click()
        page.evaluate("respond", ["Too", [product("Too Late")]])
        playwright.expect(name).to_have_value("Toor Dal")
        playwright.expect(vendor).to_have_value("Dal Supply")
        playwright.expect(dropdown).to_be_hidden()

        name.fill("Late")
        name.fill("")
        page.evaluate("respond", ["Late", [product("Late Product")]])
        playwright.expect(dropdown).to_be_hidden()

        page.reload()
        page.evaluate("respond", ["", [product("Preloaded Product", "Preloaded Supply")]])
        playwright.expect(dropdown).to_be_hidden()
        name.fill("Preloaded Product")
        playwright.expect(vendor).to_have_value("Preloaded Supply")
        browser.close()
