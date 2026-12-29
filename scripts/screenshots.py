"""Capture the README screenshots from a running instance of the app.

Starts `streamlit run app.py` on a spare port, drives it with Playwright through an installed
Chrome or Edge (no browser download needed) and writes docs/screenshots/*.png.
"""

from __future__ import annotations

import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

PORT = 8599
URL = f"http://localhost:{PORT}"
OUT = Path("docs") / "screenshots"
VIEWPORT = {"width": 1400, "height": 1000}


def wait_for_server(timeout: float = 60.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{URL}/_stcore/health", timeout=2) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.5)
    raise TimeoutError("Streamlit did not start")


def settle(page: Page) -> None:
    """Wait until Streamlit has finished running the script and charts have drawn."""
    page.wait_for_selector("[data-testid='stMetric']", timeout=120_000)
    page.wait_for_function(
        "!document.querySelector(\"[data-testid='stStatusWidget']\")", timeout=120_000)
    page.wait_for_timeout(2500)


def open_tab(page: Page, name: str) -> None:
    page.get_by_role("tab", name=name).click()
    page.wait_for_timeout(2500)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    server = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", "app.py", "--server.headless", "true",
         "--server.port", str(PORT)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        wait_for_server()
        with sync_playwright() as p:
            browser = None
            for channel in ("chrome", "msedge"):
                try:
                    browser = p.chromium.launch(channel=channel)
                    break
                except Exception:
                    continue
            if browser is None:
                browser = p.chromium.launch()
            page = browser.new_page(viewport=VIEWPORT, device_scale_factor=1)
            page.goto(URL)
            settle(page)
            page.screenshot(path=OUT / "overview.png")
            # A tall viewport makes Streamlit render every chart in the tab before capture.
            page.set_viewport_size({"width": VIEWPORT["width"], "height": 2200})
            for tab, name in (("Forecast", "forecast"), ("Anomalies", "anomalies"),
                              ("Discount what-if", "whatif")):
                open_tab(page, tab)
                page.locator("[data-testid='stTabs']").screenshot(path=OUT / f"{name}.png")
            browser.close()
    finally:
        server.terminate()
        server.wait(timeout=30)
    print(f"Wrote screenshots to {OUT}")


if __name__ == "__main__":
    main()
