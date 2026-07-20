# -*- coding: utf-8 -*-
"""Quick diagnostic to capture Odoo 19 DOM structure for menu navigation."""

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_config import *

from selenium.webdriver.common.by import By

def main():
    # Setup driver
    from selenium.webdriver.chrome.options import Options
    from selenium.webdriver.chrome.service import Service
    from webdriver_manager.chrome import ChromeDriverManager

    opts = Options()
    opts.add_argument("--start-maximized")
    opts.add_argument("--disable-notifications")
    try:
        svc = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=svc, options=opts)
    except Exception:
        driver = webdriver.Chrome(options=opts)

    driver.implicitly_wait(5)
    SS = SCREENSHOT_DIR

    try:
        # Login
        driver.get(f"{ODOO_URL}/web/login")
        time.sleep(2)
        driver.find_element(By.ID, "login").send_keys(ADMIN_USER)
        driver.find_element(By.ID, "password").send_keys(ADMIN_PASS)
        driver.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
        time.sleep(5)

        # Capture home menu HTML
        print("=== HOME MENU ===")
        apps = driver.find_elements(By.CSS_SELECTOR, "a.o_app")
        print(f"Found {len(apps)} .o_app elements")
        for app in apps:
            text = app.text.strip()
            href = app.get_attribute("href")
            classes = app.get_attribute("class")
            data_xmlid = app.get_attribute("data-menu-xmlid") or ""
            print(f"  App: '{text}' href={href} xmlid={data_xmlid}")

        # Try to find the Installment app more broadly
        print("\n=== Looking for 'Installment' anywhere ===")
        installment_links = driver.find_elements(By.XPATH,
            "//*[contains(text(), 'Installment')]")
        for el in installment_links[:10]:
            tag = el.tag_name
            text = el.text.strip()[:50]
            classes = el.get_attribute("class") or ""
            print(f"  {tag}.{classes[:40]}: '{text}'")

        # Click Installment app
        print("\n=== Clicking Installment ===")
        clicked = False
        for app in apps:
            if "Installment" in app.text:
                app.click()
                clicked = True
                print("  Clicked!")
                break

        if not clicked:
            # Try broader search
            for el in installment_links:
                try:
                    el.click()
                    clicked = True
                    print("  Clicked via text search!")
                    break
                except:
                    continue

        time.sleep(5)
        driver.save_screenshot(str(SS / "diag_after_app_click.png"))

        # Capture navbar menus
        print("\n=== NAVBAR MENUS ===")
        brand = driver.find_elements(By.CSS_SELECTOR, ".o_menu_brand")
        if brand:
            print(f"  Brand: '{brand[0].text}'")

        # Menu sections
        sections = driver.find_elements(By.CSS_SELECTOR, ".o_menu_sections > *")
        print(f"  Found {len(sections)} menu section elements")
        for sec in sections[:20]:
            tag = sec.tag_name
            text = sec.text.strip()[:60]
            classes = sec.get_attribute("class") or ""
            print(f"  [{tag}] class='{classes[:50]}' text='{text}'")

        # All dropdown toggles
        toggles = driver.find_elements(By.CSS_SELECTOR, ".o_menu_sections .dropdown-toggle")
        print(f"\n  Dropdown toggles: {len(toggles)}")
        for t in toggles:
            print(f"    Toggle: '{t.text.strip()}'")

        # All direct menu items (not in dropdowns)
        direct_items = driver.find_elements(By.CSS_SELECTOR,
            ".o_menu_sections > .o_nav_entry")
        print(f"\n  Direct nav entries: {len(direct_items)}")
        for item in direct_items:
            print(f"    Entry: '{item.text.strip()}'")

        # Click a dropdown to see submenu items
        for t in toggles:
            if t.text.strip():
                print(f"\n=== Clicking dropdown: '{t.text.strip()}' ===")
                t.click()
                time.sleep(1)
                items = driver.find_elements(By.CSS_SELECTOR,
                    ".o_menu_sections .dropdown-menu.show .dropdown-item, "
                    ".o_menu_sections .dropdown.show .dropdown-item")
                print(f"  Dropdown items: {len(items)}")
                for item in items[:20]:
                    text = item.text.strip()
                    href = item.get_attribute("href") or ""
                    print(f"    Item: '{text}' href={href[-30:]}")
                # Close by clicking elsewhere
                driver.find_element(By.CSS_SELECTOR, ".o_menu_brand").click()
                time.sleep(0.5)
                break

        driver.save_screenshot(str(SS / "diag_menu_structure.png"))
        print("\n=== DONE ===")

    finally:
        driver.quit()

if __name__ == "__main__":
    main()
