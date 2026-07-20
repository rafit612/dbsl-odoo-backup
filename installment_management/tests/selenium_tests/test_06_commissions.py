# -*- coding: utf-8 -*-
"""Test 06: Commissions — Records, Targets"""

import unittest
import time
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from test_config import BaseTestCase, logger, EXPLICIT_WAIT


class TestCommissions(BaseTestCase):
    """Test commission records and targets."""

    def test_01_commission_records_list(self):
        """Navigate to Commission Records."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Commission Records")
        time.sleep(2)
        self.screenshot("06_commission_records_list")
        rows = self.get_list_row_count()
        logger.info(f"  Commission records: {rows}")

    def test_02_commission_record_detail(self):
        """Open a commission record detail."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Commission Records")
        time.sleep(1)
        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)
            self.screenshot("06_commission_record_detail")
        else:
            logger.info("  No commission records found (expected if no payments made)")

    def test_03_commission_targets_list(self):
        """Navigate to Commission Targets."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Targets")
        time.sleep(2)
        self.screenshot("06_commission_targets_list")

    def test_04_create_commission_target(self):
        """Create a new commission target."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Targets")
        time.sleep(1)

        self.click_create_button()
        time.sleep(1)

        # Fill employee
        self.fill_field("employee_id", "Rahim Uddin", field_type="many2one")
        time.sleep(1)

        # Fill period dates
        self.fill_field("period_start", "02/01/2026")
        self.fill_field("period_end", "02/28/2026")
        time.sleep(0.5)

        # Fill target amount
        self.fill_field("target_amount", "1000000")
        time.sleep(0.5)

        self.screenshot("06_commission_target_form")

        # Try to save
        self.click_save_button()
        time.sleep(1)

        # Try to activate
        try:
            self.click_button(button_name="action_activate")
            time.sleep(1)
            self.screenshot("06_commission_target_activated")
            logger.info("  Commission target activated")
        except Exception as e:
            logger.warning(f"  Could not activate target: {e}")
            self.screenshot("06_commission_target_saved")

    def test_05_generate_commissions(self):
        """Navigate to Generate Commissions page."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Generate Commissions")
        time.sleep(2)
        self.screenshot("06_generate_commissions")


if __name__ == "__main__":
    unittest.main()
