# -*- coding: utf-8 -*-
"""Test 07: Commission Withdrawals"""

import unittest
import time
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from test_config import BaseTestCase, logger, EXPLICIT_WAIT


class TestWithdrawals(BaseTestCase):
    """Test commission withdrawal operations."""

    def test_01_withdrawals_list(self):
        """Navigate to Withdrawals list."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Withdrawals")
        time.sleep(2)
        self.screenshot("07_withdrawals_list")
        rows = self.get_list_row_count()
        logger.info(f"  Withdrawals count: {rows}")

    def test_02_create_withdrawal_wizard(self):
        """Navigate to Create Withdrawal wizard."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Create Withdrawal")
        time.sleep(2)
        self.screenshot("07_withdrawal_wizard")

        # Fill wizard fields if visible
        try:
            self.fill_field("employee_id", "Rahim Uddin", field_type="many2one")
            time.sleep(1)
            self.screenshot("07_withdrawal_wizard_filled")
        except Exception as e:
            logger.warning(f"  Could not fill withdrawal wizard: {e}")

    def test_03_withdrawal_detail(self):
        """Open a withdrawal record if one exists."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Withdrawals")
        time.sleep(1)
        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)
            self.screenshot("07_withdrawal_detail")

            # Try Submit button
            try:
                self.click_button(button_name="action_submit")
                time.sleep(1)
                self.screenshot("07_withdrawal_submitted")
            except Exception:
                logger.info("  Submit button not available (may not be in draft state)")

            # Try Approve button
            try:
                self.click_button(button_name="action_approve")
                time.sleep(1)
                self.screenshot("07_withdrawal_approved")
            except Exception:
                logger.info("  Approve button not available")
        else:
            logger.info("  No withdrawals found")


if __name__ == "__main__":
    unittest.main()
