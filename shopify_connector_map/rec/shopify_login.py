"""Open a visible browser with the recording profile so the user can log in to
Shopify once (passkey). Waits up to 30 minutes for the store admin, then
closes; the profile keeps the session for the recordings."""
import os
import time
from playwright.sync_api import sync_playwright

PROFILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shopify-profile')
STORE = 'https://admin.shopify.com/store/dbsl-odoo-connector-test'

with sync_playwright() as p:
    ctx = p.chromium.launch_persistent_context(PROFILE, channel='chrome', headless=False, viewport={'width': 1440, 'height': 900})
    page = ctx.pages[0] if ctx.pages else ctx.new_page()
    page.goto(STORE)
    t0 = time.time()
    while time.time() - t0 < 1800:
        if page.url.startswith(STORE) and page.locator('nav, [role=navigation]').count():
            print('logged in:', page.url, flush=True)
            time.sleep(5)
            break
        time.sleep(3)
    else:
        print('timed out', flush=True)
    ctx.close()
