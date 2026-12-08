"""Open the dashboard in a real browser so Streamlit Community Cloud does not put it to sleep.

A plain HTTP request does not count as a visit; the page has to load and (if asleep) the
"Yes, get this app back up!" button has to be clicked. Run by .github/workflows/keepalive.yml.
"""
import sys

from playwright.sync_api import sync_playwright

URL = sys.argv[1] if len(sys.argv) > 1 else "https://weakest-link-hhs.streamlit.app"

with sync_playwright() as p:
    page = p.chromium.launch().new_page()
    page.goto(URL, wait_until="domcontentloaded", timeout=60_000)
    wake = page.get_by_role("button", name="Yes, get this app back up!")
    try:
        wake.wait_for(timeout=15_000)
        wake.click()
        print("App was asleep; wake-up clicked.")
    except Exception:  # noqa: BLE001
        print("App was already awake.")
    page.get_by_text("The Weakest Link").first.wait_for(timeout=120_000)
    print("Dashboard loaded.")
