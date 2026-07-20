# -*- coding: utf-8 -*-
"""Test 08: Reports & PDF Generation"""

import unittest
import time
import os
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from test_config import BaseTestCase, logger, EXPLICIT_WAIT, SCREENSHOT_DIR


class TestReportsPDF(BaseTestCase):
    """Test report generation and PDF download."""

    def test_01_open_confirmed_plan(self):
        """Open a confirmed installment plan."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Installment Plans", "Confirmed Plans")
        time.sleep(2)

        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)
            self.screenshot("08_plan_for_print")
        else:
            # Try all plans
            self.navigate_to_menu("Installment", "Installment Plans", "All Plans")
            time.sleep(1)
            if self.get_list_row_count() > 0:
                self.click_list_row(0)
                time.sleep(1)
                self.screenshot("08_plan_for_print")
            else:
                logger.info("  No plans found for PDF test")

    def test_02_print_action(self):
        """Try to print/download a plan PDF."""
        self.ensure_logged_in()

        # Navigate to a plan
        self.navigate_to_menu("Installment", "Installment Plans", "All Plans")
        time.sleep(1)

        if self.get_list_row_count() == 0:
            logger.info("  No plans found, skipping PDF test")
            return

        self.click_list_row(0)
        time.sleep(1)

        # Look for Print button in the action bar
        try:
            # Try the gear/action menu
            gear_btn = self.driver.find_elements(By.CSS_SELECTOR,
                ".o_cp_action_menus .dropdown-toggle, "
                "button.o_dropdown_toggler:not(.o_searchview_dropdown_toggler)")
            if gear_btn:
                for btn in gear_btn:
                    if btn.is_displayed():
                        btn.click()
                        time.sleep(0.5)
                        break

            # Look for Print option
            print_options = self.driver.find_elements(By.XPATH,
                "//a[contains(@class, 'dropdown-item')]"
                "[contains(text(), 'Print') or contains(text(), 'PDF') or contains(text(), 'Report')]")
            if print_options:
                print_options[0].click()
                time.sleep(3)
                self.screenshot("08_plan_print_action")
                logger.info("  Print action triggered")
            else:
                logger.info("  No print options found in action menu")
                self.screenshot("08_plan_action_menu")
        except Exception as e:
            logger.warning(f"  Could not trigger print: {e}")

    def test_03_plan_view_invoices(self):
        """Test view invoices action on a plan."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Installment Plans", "All Plans")
        time.sleep(1)

        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)

            # Try to click View Invoices
            try:
                self.click_button(button_name="action_view_invoices")
                time.sleep(2)
                self.screenshot("08_plan_invoices")
            except Exception:
                logger.info("  View Invoices button not available")

            # Try View Schedule
            try:
                self.go_back()
                time.sleep(1)
                self.click_button(button_name="action_view_installment_schedule")
                time.sleep(2)
                self.screenshot("08_plan_schedule_view")
            except Exception:
                logger.info("  View Schedule button not available")
        else:
            logger.info("  No plans found")


if __name__ == "__main__":
    unittest.main()
