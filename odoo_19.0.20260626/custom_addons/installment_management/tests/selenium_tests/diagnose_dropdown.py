# -*- coding: utf-8 -*-
"""Diagnose dropdown menu item selectors in Odoo 19."""

import sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_config import *
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

def main():
    opts = Options()
    opts.add_argument("--start-maximized")
    opts.add_argument("--disable-notifications")
    try:
        svc = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=svc, options=opts)
    except:
        driver = webdriver.Chrome(options=opts)

    driver.implicitly_wait(5)

    try:
        # Login
        driver.get(f"{ODOO_URL}/web/login")
        time.sleep(2)
        driver.find_element(By.ID, "login").send_keys(ADMIN_USER)
        driver.find_element(By.ID, "password").send_keys(ADMIN_PASS)
        driver.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
        time.sleep(5)

        # Click Installment app
        apps = driver.find_elements(By.CSS_SELECTOR, "a.o_app")
        for app in apps:
            if "Installment" in app.text:
                app.click()
                break
        time.sleep(5)

        # Click "Installment Plans" dropdown
        toggles = driver.find_elements(By.CSS_SELECTOR, ".o_menu_sections .dropdown-toggle")
        for t in toggles:
            if "Installment Plans" in t.text:
                t.click()
                time.sleep(2)
                break

        driver.save_screenshot(str(SCREENSHOT_DIR / "diag_dropdown_open.png"))

        # Dump all visible elements in the dropdown area
        print("=== After clicking 'Installment Plans' dropdown ===")

        # Try various selectors for dropdown items
        selectors = [
            ".dropdown-menu .dropdown-item",
            ".dropdown-menu.show .dropdown-item",
            ".o-dropdown--menu .dropdown-item",
            ".o-dropdown--menu a",
            ".dropdown.show .dropdown-menu a",
            ".o-dropdown.show .o-dropdown--menu a",
            "[role='menu'] a",
            "[role='menu'] .dropdown-item",
            ".o-navigable",
            ".o_menu_sections .dropdown-menu a",
            ".o_menu_sections .show a",
            ".o_menu_sections .dropdown.show a",
            ".o_menu_sections [class*='menu'] a",
        ]

        for sel in selectors:
            items = driver.find_elements(By.CSS_SELECTOR, sel)
            visible = [i for i in items if i.is_displayed()]
            if visible:
                print(f"\n  Selector: '{sel}' => {len(visible)} visible items")
                for item in visible[:10]:
                    print(f"    '{item.text.strip()[:40]}' tag={item.tag_name} "
                          f"class='{(item.get_attribute('class') or '')[:50]}'")

        # Try xpath approach
        print("\n=== XPath search for dropdown items ===")
        items = driver.find_elements(By.XPATH,
            "//div[contains(@class, 'dropdown') or contains(@class, 'menu')]"
            "//a[contains(@class, 'dropdown-item') or contains(@class, 'o-navigable')]")
        visible_items = [i for i in items if i.is_displayed()]
        print(f"  Found {len(visible_items)} visible items")
        for item in visible_items[:15]:
            print(f"    '{item.text.strip()[:40]}' class='{(item.get_attribute('class') or '')[:60]}'")

        # Dump parent container HTML (truncated)
        menu_sections = driver.find_elements(By.CSS_SELECTOR, ".o_menu_sections")
        if menu_sections:
            html = menu_sections[0].get_attribute("innerHTML")
            # Just dump enough to see structure
            print(f"\n=== o_menu_sections innerHTML (first 3000 chars) ===")
            print(html[:3000])

    finally:
        driver.quit()

if __name__ == "__main__":
    main()
