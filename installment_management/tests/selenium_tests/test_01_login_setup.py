# -*- coding: utf-8 -*-
"""Test 01: Login and Module Access"""

import unittest
import time
from selenium.webdriver.common.by import By
from test_config import BaseTestCase, logger, ODOO_URL


class TestLoginSetup(BaseTestCase):
    """Test login functionality and module access."""

    def test_01_login_page(self):
        """Navigate to login page and take screenshot."""
        self.driver.get(f"{ODOO_URL}/web/login")
        time.sleep(2)
        self.screenshot("01_login_page")
        login_input = self.driver.find_elements(By.ID, "login")
        self.assertTrue(len(login_input) > 0, "Login form should be present")

    def test_02_login_success(self):
        """Login with admin credentials."""
        self.login()
        self.screenshot("01_dashboard_after_login")
        current_url = self.driver.current_url
        self.assertNotIn("/web/login", current_url, "Should have navigated away from login page")

    def test_03_access_installment_module(self):
        """Access the Installment module from main menu."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment")
        time.sleep(2)
        self.screenshot("01_installment_module_home")
        # Verify the menu brand shows "Installment"
        brand = self.driver.find_elements(By.CSS_SELECTOR, ".o_menu_brand")
        self.assertTrue(brand and "Installment" in brand[0].text,
                       "Should be on the Installment module")


if __name__ == "__main__":
    unittest.main()
