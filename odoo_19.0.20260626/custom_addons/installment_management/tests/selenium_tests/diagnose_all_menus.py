# -*- coding: utf-8 -*-
"""Dump all dropdown menus in Installment module."""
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
        driver.get(f"{ODOO_URL}/web/login")
        time.sleep(2)
        driver.find_element(By.ID, "login").send_keys(ADMIN_USER)
        driver.find_element(By.ID, "password").send_keys(ADMIN_PASS)
        driver.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
        time.sleep(5)

        # Go to Installment
        for app in driver.find_elements(By.CSS_SELECTOR, "a.o_app"):
            if "Installment" in app.text:
                app.click()
                break
        time.sleep(4)

        # Click each dropdown toggle and dump items
        toggles = driver.find_elements(By.CSS_SELECTOR, ".o_menu_sections .dropdown-toggle")
        for t in toggles:
            name = t.text.strip()
            print(f"\n=== Dropdown: '{name}' ===")
            t.click()
            time.sleep(1)

            # Get items
            items = driver.find_elements(By.CSS_SELECTOR, ".dropdown-menu .dropdown-item")
            visible = [i for i in items if i.is_displayed()]
            for item in visible:
                txt = item.text.strip()
                cls = (item.get_attribute("class") or "")[:80]
                print(f"  Item: '{txt}' class='{cls}'")

            # Check for nested dropdown toggles
            nested = driver.find_elements(By.CSS_SELECTOR, ".dropdown-menu .dropdown-toggle")
            nested_visible = [n for n in nested if n.is_displayed()]
            if nested_visible:
                for nt in nested_visible:
                    print(f"  NESTED TOGGLE: '{nt.text.strip()}'")
                    nt.click()
                    time.sleep(0.5)
                    nested_items = driver.find_elements(By.CSS_SELECTOR, ".dropdown-menu .dropdown-item")
                    nested_vis = [i for i in nested_items if i.is_displayed()]
                    for ni in nested_vis:
                        if ni.text.strip() not in [i.text.strip() for i in visible]:
                            print(f"    Sub-item: '{ni.text.strip()}'")

            # Take screenshot
            driver.save_screenshot(str(SCREENSHOT_DIR / f"diag_menu_{name.lower().replace(' ','_')}.png"))

            # Close dropdown
            driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
            time.sleep(0.3)

    finally:
        driver.quit()

if __name__ == "__main__":
    main()
