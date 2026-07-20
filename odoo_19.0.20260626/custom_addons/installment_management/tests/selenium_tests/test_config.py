# -*- coding: utf-8 -*-
"""
Shared configuration and base test class for Selenium tests.
"""

import os
import sys
import time
import unittest
import logging
from pathlib import Path

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import (
    TimeoutException, NoSuchElementException,
    ElementClickInterceptedException, StaleElementReferenceException
)
from webdriver_manager.chrome import ChromeDriverManager

# ─── Configuration ───────────────────────────────────────────────────────────
ODOO_URL = "http://localhost:8069"
ODOO_DB = "odoo19enterprise"
ADMIN_USER = "admin"
ADMIN_PASS = "admin"

# Screenshot directory
MODULE_DIR = Path(__file__).resolve().parent.parent.parent  # installment_management/
SCREENSHOT_DIR = MODULE_DIR / "static" / "screenshot"
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

# Timeouts
IMPLICIT_WAIT = 10
EXPLICIT_WAIT = 20
PAGE_LOAD_WAIT = 30

# Logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger('selenium_tests')


class BaseTestCase(unittest.TestCase):
    """Base test case with Selenium WebDriver setup and Odoo helpers."""

    driver = None
    _logged_in = False

    @classmethod
    def setUpClass(cls):
        """Create Chrome WebDriver once per test class."""
        super().setUpClass()
        chrome_options = Options()
        chrome_options.add_argument("--start-maximized")
        chrome_options.add_argument("--disable-notifications")
        chrome_options.add_argument("--disable-popup-blocking")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        # Allow downloads
        prefs = {
            "download.default_directory": str(SCREENSHOT_DIR),
            "download.prompt_for_download": False,
            "plugins.always_open_pdf_externally": True,
        }
        chrome_options.add_experimental_option("prefs", prefs)

        try:
            service = Service(ChromeDriverManager().install())
            cls.driver = webdriver.Chrome(service=service, options=chrome_options)
        except Exception:
            # Fallback: try system chromedriver
            cls.driver = webdriver.Chrome(options=chrome_options)

        cls.driver.implicitly_wait(IMPLICIT_WAIT)
        cls.driver.set_page_load_timeout(PAGE_LOAD_WAIT)
        cls._logged_in = False

    @classmethod
    def tearDownClass(cls):
        """Quit WebDriver after all tests in this class."""
        if cls.driver:
            cls.driver.quit()
        super().tearDownClass()

    # ─── Screenshot ──────────────────────────────────────────────────────

    def screenshot(self, name):
        """Save a screenshot to SCREENSHOT_DIR/{name}.png"""
        filepath = SCREENSHOT_DIR / f"{name}.png"
        try:
            self.driver.save_screenshot(str(filepath))
            logger.info(f"Screenshot saved: {filepath.name}")
        except Exception as e:
            logger.error(f"Screenshot failed ({name}): {e}")
        return filepath

    def screenshot_on_failure(self, name):
        """Take a screenshot with _FAILED suffix on failure."""
        return self.screenshot(f"{name}_FAILED")

    # ─── Login ───────────────────────────────────────────────────────────

    def login(self, user=ADMIN_USER, password=ADMIN_PASS):
        """Log into Odoo and wait for the web client to load."""
        d = self.driver
        d.get(f"{ODOO_URL}/web/login")
        time.sleep(2)

        # Select database if dropdown exists
        try:
            db_select = d.find_element(By.NAME, "db")
            from selenium.webdriver.support.ui import Select
            Select(db_select).select_by_value(ODOO_DB)
        except NoSuchElementException:
            pass

        # Fill credentials
        login_input = d.find_element(By.ID, "login")
        login_input.clear()
        login_input.send_keys(user)

        password_input = d.find_element(By.ID, "password")
        password_input.clear()
        password_input.send_keys(password)

        # Click login
        d.find_element(By.CSS_SELECTOR, "button[type='submit']").click()

        # Wait for home menu to load (a.o_app elements appear)
        wait = WebDriverWait(d, PAGE_LOAD_WAIT)
        try:
            wait.until(EC.presence_of_element_located((
                By.CSS_SELECTOR, "a.o_app, .o_menu_brand, .o_action_manager"
            )))
        except TimeoutException:
            pass
        time.sleep(2)
        self.__class__._logged_in = True
        logger.info("Login successful")

    def ensure_logged_in(self):
        """Ensure we are logged in, login if not."""
        if not self._logged_in:
            self.login()
        else:
            # Verify session is still valid by checking URL
            current = self.driver.current_url
            if "/web/login" in current or current == f"{ODOO_URL}/":
                self.login()

    # ─── Navigation ──────────────────────────────────────────────────────

    def navigate_to_menu(self, *menu_path):
        """
        Navigate through Odoo 19 menu hierarchy.
        Odoo 19 structure:
          - Home: grid of a.o_app elements
          - Inside app: .o_menu_sections with:
            - button.dropdown-toggle for grouped menus (Installment Plans, Commission, Configuration)
            - a.o_nav_entry for direct entries (Payment Schedule, Pending Payments, etc.)
            - After clicking dropdown-toggle: .dropdown-menu .dropdown-item for sub-items

        Examples:
          navigate_to_menu("Installment")
          navigate_to_menu("Installment", "Payment Schedule")
          navigate_to_menu("Installment", "Installment Plans", "All Plans")
          navigate_to_menu("Installment", "Configuration", "Interest Rates")
          navigate_to_menu("Installment", "Commission", "Commission Rates", "Hierarchy Rates")
        """
        d = self.driver
        if not menu_path:
            return

        top_menu = menu_path[0]

        # Check if we're already on this app
        brand = d.find_elements(By.CSS_SELECTOR, ".o_menu_brand")
        if not (brand and brand[0].text.strip() == top_menu):
            self._click_top_menu(top_menu)
            self.wait_for_page_load()
            time.sleep(1)

        # Process remaining menu levels
        remaining = list(menu_path[1:])
        if not remaining:
            return

        # Close any open dropdown first
        self._close_open_dropdowns()

        # In Odoo 19, the menu structure is flat with dropdown groups:
        # Direct items: "Payment Schedule", "Pending Payments", etc. (a.o_nav_entry)
        # Group toggles: "Installment Plans", "Commission", "Configuration" (button.dropdown-toggle)
        # After clicking a group toggle, sub-items appear as .dropdown-menu .dropdown-item

        # Strategy: Walk remaining items.
        # Each item is either a direct nav entry or a dropdown toggle.
        # If it's a toggle, click it, then look for the next item in the dropdown.
        while remaining:
            item_name = remaining.pop(0)

            # First check if it's a direct nav entry (top-level clickable link)
            direct = d.find_elements(By.XPATH,
                f"//div[contains(@class, 'o_menu_sections')]"
                f"//a[contains(@class, 'o_nav_entry')]"
                f"[normalize-space(text())='{item_name}']")
            if direct and direct[0].is_displayed():
                direct[0].click()
                self.wait_for_page_load()
                continue

            # Check if it's a dropdown toggle (group header)
            toggles = d.find_elements(By.CSS_SELECTOR, ".o_menu_sections .dropdown-toggle")
            clicked_toggle = False
            for toggle in toggles:
                if toggle.text.strip() == item_name:
                    toggle.click()
                    time.sleep(0.8)
                    clicked_toggle = True
                    break

            if clicked_toggle:
                # If there are more items, find the next one in the dropdown
                if remaining:
                    next_item = remaining.pop(0)
                    self._click_dropdown_item(next_item)
                    self.wait_for_page_load()
                # If no more items, the toggle itself is the destination (unlikely)
                continue

            # Fallback: check if it's already a visible dropdown item
            self._click_dropdown_item(item_name)
            self.wait_for_page_load()

    def _click_top_menu(self, menu_name):
        """Click a top-level Odoo app from the home menu grid."""
        d = self.driver
        wait = WebDriverWait(d, EXPLICIT_WAIT)

        # Navigate to home menu
        d.get(f"{ODOO_URL}/odoo")
        time.sleep(2)

        # In Odoo 19, home menu has a.o_app elements with text in .o_caption
        apps = wait.until(EC.presence_of_all_elements_located((
            By.CSS_SELECTOR, "a.o_app"
        )))
        for app in apps:
            if menu_name in app.text:
                app.click()
                return

        raise NoSuchElementException(f"App '{menu_name}' not found in home menu")

    def _click_dropdown_item(self, item_name):
        """Click an item inside an already-open dropdown menu."""
        d = self.driver
        wait = WebDriverWait(d, 10)

        # Look for visible dropdown items matching the name
        try:
            item = wait.until(EC.element_to_be_clickable((
                By.XPATH,
                f"//div[contains(@class, 'dropdown-menu') or contains(@class, 'o-dropdown--menu')]"
                f"//a[contains(@class, 'dropdown-item')]"
                f"[normalize-space(text())='{item_name}']"
            )))
            item.click()
            return
        except TimeoutException:
            pass

        # Fallback: search all visible dropdown-items
        items = d.find_elements(By.CSS_SELECTOR, ".dropdown-menu .dropdown-item")
        for item in items:
            if item.is_displayed() and item.text.strip() == item_name:
                item.click()
                return

        # Try nested dropdown: some menus have sub-dropdowns (Commission > Commission Rates > Hierarchy Rates)
        # Click through visible dropdown toggles inside the dropdown
        nested_toggles = d.find_elements(By.CSS_SELECTOR,
            ".dropdown-menu .dropdown-toggle, .o-dropdown--menu .dropdown-toggle")
        for toggle in nested_toggles:
            if toggle.is_displayed():
                toggle.click()
                time.sleep(0.5)
                items = d.find_elements(By.CSS_SELECTOR, ".dropdown-menu .dropdown-item")
                for item in items:
                    if item.is_displayed() and item.text.strip() == item_name:
                        item.click()
                        return

        raise NoSuchElementException(f"Dropdown item '{item_name}' not found")

    def _close_open_dropdowns(self):
        """Close any open dropdown menus by pressing Escape."""
        try:
            open_menus = self.driver.find_elements(By.CSS_SELECTOR,
                ".o_menu_sections .dropdown-toggle.show, "
                ".o_menu_sections .dropdown-toggle[aria-expanded='true']")
            if open_menus:
                self.driver.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
                time.sleep(0.3)
        except Exception:
            pass

    # ─── Page load helpers ───────────────────────────────────────────────

    def wait_for_page_load(self, timeout=EXPLICIT_WAIT):
        """Wait for Odoo loading overlay/spinner to disappear and content to load."""
        d = self.driver
        time.sleep(0.5)

        # Wait for loading overlay to disappear
        try:
            WebDriverWait(d, timeout).until_not(
                EC.presence_of_element_located((By.CSS_SELECTOR, ".o_loading"))
            )
        except TimeoutException:
            pass

        # Wait for RPC loading indicator
        try:
            WebDriverWait(d, 3).until_not(
                EC.presence_of_element_located((By.CSS_SELECTOR, ".o_loading_indicator"))
            )
        except TimeoutException:
            pass

        # Wait for blockUI overlay
        try:
            WebDriverWait(d, 3).until_not(
                EC.visibility_of_element_located((By.CSS_SELECTOR, ".blockUI, .o_blockUI"))
            )
        except TimeoutException:
            pass

        time.sleep(0.5)

    def wait_for_list_view(self, timeout=EXPLICIT_WAIT):
        """Wait for Odoo list/tree view to load."""
        wait = WebDriverWait(self.driver, timeout)
        try:
            wait.until(EC.presence_of_element_located((
                By.CSS_SELECTOR, ".o_list_view, .o_kanban_view, .o_form_view"
            )))
        except TimeoutException:
            pass
        self.wait_for_page_load()

    def wait_for_form_view(self, timeout=EXPLICIT_WAIT):
        """Wait for Odoo form view to load."""
        wait = WebDriverWait(self.driver, timeout)
        try:
            wait.until(EC.presence_of_element_located((
                By.CSS_SELECTOR, ".o_form_view"
            )))
        except TimeoutException:
            pass
        self.wait_for_page_load()

    # ─── Form interaction helpers ────────────────────────────────────────

    def fill_field(self, field_name, value, field_type="char"):
        """
        Fill an Odoo form field by its name attribute.
        Supports: char, float, integer, text, many2one, selection, date, boolean
        """
        d = self.driver
        wait = WebDriverWait(d, EXPLICIT_WAIT)

        if field_type == "many2one":
            self._fill_many2one(field_name, value)
        elif field_type == "selection":
            self._fill_selection(field_name, value)
        elif field_type == "boolean":
            self._fill_boolean(field_name, value)
        elif field_type == "date":
            self._fill_date(field_name, value)
        else:
            # char, float, integer, text
            try:
                input_el = wait.until(EC.presence_of_element_located((
                    By.CSS_SELECTOR, f".o_field_widget[name='{field_name}'] input, "
                                     f".o_field_widget[name='{field_name}'] textarea"
                )))
                input_el.click()
                input_el.clear()
                # Use keyboard to clear
                input_el.send_keys(Keys.CONTROL, "a")
                input_el.send_keys(str(value))
                # Click outside to trigger onchange
                time.sleep(0.3)
            except TimeoutException:
                logger.warning(f"Could not find field '{field_name}' as {field_type}")

    def _fill_many2one(self, field_name, value):
        """Fill a Many2one field by typing and selecting from autocomplete."""
        d = self.driver
        wait = WebDriverWait(d, EXPLICIT_WAIT)

        try:
            m2o_input = wait.until(EC.presence_of_element_located((
                By.CSS_SELECTOR, f".o_field_widget[name='{field_name}'] input"
            )))
            m2o_input.click()
            time.sleep(0.3)
            m2o_input.clear()
            m2o_input.send_keys(str(value))
            time.sleep(1)  # Wait for autocomplete dropdown

            # Click first dropdown option
            try:
                dropdown_item = wait.until(EC.element_to_be_clickable((
                    By.CSS_SELECTOR,
                    ".o-autocomplete--dropdown-menu .o-autocomplete--dropdown-item a, "
                    ".o_m2o_dropdown_option a, "
                    "ul.o-autocomplete--dropdown-menu li a"
                )))
                dropdown_item.click()
            except TimeoutException:
                # Try alternate: just press Enter or Tab
                m2o_input.send_keys(Keys.RETURN)
            time.sleep(0.5)
        except TimeoutException:
            logger.warning(f"Could not fill Many2one field '{field_name}'")

    def _fill_selection(self, field_name, value):
        """Fill a Selection field."""
        d = self.driver
        wait = WebDriverWait(d, EXPLICIT_WAIT)

        try:
            select_el = wait.until(EC.presence_of_element_located((
                By.CSS_SELECTOR, f".o_field_widget[name='{field_name}'] select"
            )))
            from selenium.webdriver.support.ui import Select
            Select(select_el).select_by_value(value)
        except TimeoutException:
            # Try radio or custom widget
            try:
                option = d.find_element(By.CSS_SELECTOR,
                    f".o_field_widget[name='{field_name}'] "
                    f"*[data-value='{value}'], "
                    f".o_field_widget[name='{field_name}'] option[value='{value}']")
                option.click()
            except NoSuchElementException:
                logger.warning(f"Could not fill Selection field '{field_name}'")

    def _fill_boolean(self, field_name, value):
        """Toggle a Boolean field."""
        d = self.driver
        try:
            checkbox = d.find_element(By.CSS_SELECTOR,
                f".o_field_widget[name='{field_name}'] input[type='checkbox']")
            is_checked = checkbox.is_selected()
            if bool(value) != is_checked:
                checkbox.click()
        except NoSuchElementException:
            # Try the boolean toggle widget
            try:
                toggle = d.find_element(By.CSS_SELECTOR,
                    f".o_field_widget[name='{field_name}']")
                is_active = "o_boolean_toggle--checked" in toggle.get_attribute("class") or \
                            toggle.find_elements(By.CSS_SELECTOR, "input:checked")
                if bool(value) != bool(is_active):
                    toggle.click()
            except NoSuchElementException:
                logger.warning(f"Could not fill Boolean field '{field_name}'")

    def _fill_date(self, field_name, value):
        """Fill a Date field. Value should be 'MM/DD/YYYY' or 'YYYY-MM-DD'."""
        d = self.driver
        wait = WebDriverWait(d, EXPLICIT_WAIT)
        try:
            date_input = wait.until(EC.presence_of_element_located((
                By.CSS_SELECTOR, f".o_field_widget[name='{field_name}'] input"
            )))
            date_input.click()
            date_input.send_keys(Keys.CONTROL, "a")
            date_input.send_keys(str(value))
            date_input.send_keys(Keys.TAB)
            time.sleep(0.3)
        except TimeoutException:
            logger.warning(f"Could not fill Date field '{field_name}'")

    # ─── Button helpers ──────────────────────────────────────────────────

    def click_button(self, button_name=None, button_text=None, css_selector=None):
        """
        Click an Odoo button by name attribute, visible text, or CSS selector.
        """
        d = self.driver
        wait = WebDriverWait(d, EXPLICIT_WAIT)

        try:
            if css_selector:
                btn = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, css_selector)))
            elif button_name:
                btn = wait.until(EC.element_to_be_clickable((
                    By.CSS_SELECTOR, f"button[name='{button_name}']"
                )))
            elif button_text:
                btn = wait.until(EC.element_to_be_clickable((
                    By.XPATH, f"//button[contains(normalize-space(.), '{button_text}')]"
                )))
            else:
                raise ValueError("Provide button_name, button_text, or css_selector")

            # Scroll into view
            d.execute_script("arguments[0].scrollIntoView({block: 'center'});", btn)
            time.sleep(0.3)
            btn.click()
            self.wait_for_page_load()
        except TimeoutException:
            logger.warning(f"Could not click button: name={button_name}, text={button_text}")
            raise

    def click_create_button(self):
        """Click the 'New' / 'Create' button in list view."""
        d = self.driver
        wait = WebDriverWait(d, EXPLICIT_WAIT)
        try:
            btn = wait.until(EC.element_to_be_clickable((
                By.CSS_SELECTOR,
                ".o_list_button_add, .o_cp_buttons .o-kanban-button-new, "
                "button.o_list_button_add, button.btn-primary:not(.d-none)"
            )))
            btn.click()
            self.wait_for_form_view()
        except TimeoutException:
            # Try by text
            btn = wait.until(EC.element_to_be_clickable((
                By.XPATH, "//button[contains(text(), 'New') or contains(text(), 'Create')]"
            )))
            btn.click()
            self.wait_for_form_view()

    def click_save_button(self):
        """Click the save button (Odoo 19 may auto-save, but try explicit save)."""
        d = self.driver
        try:
            save_btns = d.find_elements(By.CSS_SELECTOR,
                ".o_form_button_save, button.o_form_button_save, "
                ".o_cp_buttons .o_form_button_save")
            if save_btns:
                for btn in save_btns:
                    if btn.is_displayed():
                        btn.click()
                        self.wait_for_page_load()
                        return True
            # Try clicking outside the form (triggers auto-save in Odoo 17+)
            breadcrumb = d.find_elements(By.CSS_SELECTOR, ".o_breadcrumb")
            if breadcrumb:
                breadcrumb[0].click()
                time.sleep(0.5)
            return True
        except Exception:
            return False

    def click_discard_button(self):
        """Click the discard button."""
        d = self.driver
        try:
            btn = d.find_element(By.CSS_SELECTOR,
                ".o_form_button_cancel, button.o_form_button_cancel")
            btn.click()
            time.sleep(0.5)
            # Handle "Discard changes?" dialog
            try:
                confirm = d.find_element(By.CSS_SELECTOR, ".modal .btn-primary")
                confirm.click()
            except NoSuchElementException:
                pass
        except NoSuchElementException:
            pass

    # ─── List view helpers ───────────────────────────────────────────────

    def click_list_row(self, index=0):
        """Click a row in the list view. Index 0 = first row."""
        d = self.driver
        wait = WebDriverWait(d, EXPLICIT_WAIT)
        rows = wait.until(EC.presence_of_all_elements_located((
            By.CSS_SELECTOR, ".o_list_view .o_data_row"
        )))
        if rows and len(rows) > index:
            rows[index].click()
            self.wait_for_form_view()
            return True
        return False

    def get_list_row_count(self):
        """Get number of rows in the current list view."""
        try:
            rows = self.driver.find_elements(By.CSS_SELECTOR, ".o_list_view .o_data_row")
            return len(rows)
        except Exception:
            return 0

    # ─── Dialog/Modal helpers ────────────────────────────────────────────

    def wait_for_modal(self, timeout=EXPLICIT_WAIT):
        """Wait for a modal dialog to appear."""
        wait = WebDriverWait(self.driver, timeout)
        return wait.until(EC.visibility_of_element_located((
            By.CSS_SELECTOR, ".modal.show .modal-content, .modal .modal-content"
        )))

    def close_modal(self):
        """Close the currently open modal."""
        d = self.driver
        try:
            close_btn = d.find_element(By.CSS_SELECTOR,
                ".modal.show .btn-close, .modal .modal-header .close")
            close_btn.click()
        except NoSuchElementException:
            try:
                d.find_element(By.CSS_SELECTOR,
                    ".modal.show .modal-footer .btn-secondary, "
                    ".modal .modal-footer button[data-dismiss='modal']").click()
            except NoSuchElementException:
                # Press Escape
                d.find_element(By.TAG_NAME, "body").send_keys(Keys.ESCAPE)
        time.sleep(0.5)

    # ─── Utility ─────────────────────────────────────────────────────────

    def safe_step(self, step_name, func, *args, **kwargs):
        """
        Execute a test step safely. On failure, take a screenshot and log the error.
        Returns (success: bool, result).
        """
        try:
            result = func(*args, **kwargs)
            logger.info(f"  PASS: {step_name}")
            return True, result
        except Exception as e:
            logger.error(f"  FAIL: {step_name} — {e}")
            self.screenshot_on_failure(step_name.replace(" ", "_").lower())
            return False, None

    def go_back(self):
        """Click the breadcrumb back button."""
        d = self.driver
        try:
            back = d.find_elements(By.CSS_SELECTOR,
                ".o_breadcrumb .o_back_button a, .breadcrumb-item a")
            if back:
                back[0].click()
                self.wait_for_page_load()
                return True
        except Exception:
            pass
        d.back()
        self.wait_for_page_load()
        return True


# ─── Standalone helper to run a single test class ────────────────────────────

def run_test_class(test_class):
    """Run a single test class and return (tests_run, failures, errors)."""
    suite = unittest.TestLoader().loadTestsFromTestCase(test_class)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return result.testsRun, len(result.failures), len(result.errors)
