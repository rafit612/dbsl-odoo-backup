# -*- coding: utf-8 -*-
"""Test 09: SMS Templates — List, Detail, Preview, SMS Log"""

import unittest
import time
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from test_config import BaseTestCase, logger, EXPLICIT_WAIT


class TestSMSTemplates(BaseTestCase):
    """Test SMS template management and preview."""

    def test_01_sms_templates_list(self):
        """Navigate to SMS Templates list."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "SMS Templates")
        time.sleep(2)
        self.screenshot("09_sms_templates_list")
        rows = self.get_list_row_count()
        logger.info(f"  SMS templates count: {rows}")

    def test_02_sms_template_form(self):
        """Open an SMS template form."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "SMS Templates")
        time.sleep(1)

        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)
            self.screenshot("09_sms_template_form")

            # Check template fields are visible
            try:
                name_field = self.driver.find_elements(By.CSS_SELECTOR,
                    ".o_field_widget[name='name']")
                msg_field = self.driver.find_elements(By.CSS_SELECTOR,
                    ".o_field_widget[name='message']")
                type_field = self.driver.find_elements(By.CSS_SELECTOR,
                    ".o_field_widget[name='template_type']")
                logger.info(f"  Fields found - name: {bool(name_field)}, "
                           f"message: {bool(msg_field)}, type: {bool(type_field)}")
            except Exception:
                pass
        else:
            logger.info("  No SMS templates found")

    def test_03_sms_preview(self):
        """Preview an SMS template."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "SMS Templates")
        time.sleep(1)

        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)

            # Click Preview SMS button
            try:
                self.click_button(button_name="action_preview_sms")
                time.sleep(2)

                # Wait for preview wizard
                self.wait_for_modal()
                self.screenshot("09_sms_preview_result")

                # Check preview content
                preview_field = self.driver.find_elements(By.CSS_SELECTOR,
                    ".modal .o_field_widget[name='preview_message']")
                if preview_field:
                    logger.info("  SMS preview loaded successfully")

                # Check character count
                char_count = self.driver.find_elements(By.CSS_SELECTOR,
                    ".modal .o_field_widget[name='character_count']")
                sms_count = self.driver.find_elements(By.CSS_SELECTOR,
                    ".modal .o_field_widget[name='sms_count']")
                if char_count or sms_count:
                    logger.info("  Character/SMS count fields visible")

                # Close the wizard
                self.close_modal()
                time.sleep(0.5)
            except TimeoutException:
                logger.warning("  Preview SMS button not found or wizard didn't open")
                self.screenshot("09_sms_preview_failed")
        else:
            logger.info("  No SMS templates to preview")

    def test_04_sms_log_list(self):
        """Navigate to SMS Log."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "SMS Log")
        time.sleep(2)
        self.screenshot("09_sms_log_list")
        rows = self.get_list_row_count()
        logger.info(f"  SMS log entries: {rows}")

    def test_05_sms_template_available_variables(self):
        """Check available variables section on template form."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Configuration", "SMS Templates")
        time.sleep(1)

        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)

            # Scroll to see available variables
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight);")
            time.sleep(1)
            self.screenshot("09_sms_template_variables")

            # Check for available_variables field
            vars_field = self.driver.find_elements(By.CSS_SELECTOR,
                ".o_field_widget[name='available_variables']")
            if vars_field:
                logger.info("  Available variables section found")
            else:
                logger.info("  Available variables section not visible")
        else:
            logger.info("  No SMS templates found")


if __name__ == "__main__":
    unittest.main()
