# -*- coding: utf-8 -*-
"""Test 02: Configuration — Interest Rates, Penalties, Payment Types, SMS Templates"""

import unittest
import time
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from test_config import BaseTestCase, logger, EXPLICIT_WAIT


class TestConfiguration(BaseTestCase):
    """Test configuration pages and CRUD operations."""

    def test_01_interest_rates_list(self):
        """Navigate to Interest Rates list view."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "Interest Rates")
        time.sleep(2)
        self.screenshot("02_interest_rates_list")
        rows = self.get_list_row_count()
        logger.info(f"  Interest rates count: {rows}")

    def test_02_interest_rate_form(self):
        """Open an interest rate record."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "Interest Rates")
        time.sleep(1)
        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)
            self.screenshot("02_interest_rate_form")
        else:
            # Create one
            self.click_create_button()
            self.fill_field("name", "Test Rate 10%")
            self.fill_field("duration_months", "12")
            self.fill_field("interest_rate", "10.0")
            time.sleep(1)
            self.screenshot("02_interest_rate_form")
            self.click_discard_button()

    def test_03_penalty_config_list(self):
        """Navigate to Penalty Configurations."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "Penalty Configurations")
        time.sleep(2)
        self.screenshot("02_penalty_config_list")

    def test_04_penalty_config_form(self):
        """Open a penalty config record."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "Penalty Configurations")
        time.sleep(1)
        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)
            self.screenshot("02_penalty_config_form")
        else:
            logger.info("  No penalty configs found, skipping form view")

    def test_05_payment_types_list(self):
        """Navigate to Payment Types."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "Payment Types")
        time.sleep(2)
        self.screenshot("02_payment_types_list")
        rows = self.get_list_row_count()
        logger.info(f"  Payment types count: {rows}")

    def test_06_sms_templates_list(self):
        """Navigate to SMS Templates."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "SMS Templates")
        time.sleep(2)
        self.screenshot("02_sms_templates_list")

    def test_07_sms_template_detail(self):
        """Open an SMS template and preview it."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "SMS Templates")
        time.sleep(1)
        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)
            self.screenshot("02_sms_template_detail")

            # Try to click Preview SMS button
            try:
                self.click_button(button_name="action_preview_sms")
                time.sleep(1)
                self.screenshot("02_sms_preview_wizard")
                self.close_modal()
            except Exception as e:
                logger.warning(f"  Could not preview SMS: {e}")
        else:
            logger.info("  No SMS templates found")

    def test_08_sms_log_list(self):
        """Navigate to SMS Log."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "SMS Log")
        time.sleep(2)
        self.screenshot("02_sms_log_list")


if __name__ == "__main__":
    unittest.main()
