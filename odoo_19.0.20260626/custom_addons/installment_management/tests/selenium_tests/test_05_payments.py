# -*- coding: utf-8 -*-
"""Test 05: Payments — Schedule, Pending, Record Payment, Receipts, Overdue"""

import unittest
import time
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from test_config import BaseTestCase, logger, EXPLICIT_WAIT


class TestPayments(BaseTestCase):
    """Test payment schedule and payment operations."""

    def test_01_payment_schedule_list(self):
        """Navigate to Payment Schedule."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Payment Schedule")
        time.sleep(2)
        self.screenshot("05_payment_schedule_list")
        rows = self.get_list_row_count()
        logger.info(f"  Payment schedule rows: {rows}")

    def test_02_pending_payments(self):
        """Navigate to Pending Payments."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Pending Payments")
        time.sleep(2)
        self.screenshot("05_pending_payments")
        rows = self.get_list_row_count()
        logger.info(f"  Pending payments: {rows}")

    def test_03_schedule_line_detail(self):
        """Open a schedule line detail."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Payment Schedule")
        time.sleep(1)
        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)
            self.screenshot("05_schedule_line_detail")
        else:
            logger.info("  No schedule lines found")

    def test_04_record_payment_wizard(self):
        """Try to open the Record Payment wizard."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Pending Payments")
        time.sleep(1)

        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)

            # Try to find and click the Record Payment button
            try:
                # Look for payment-related buttons
                pay_buttons = self.driver.find_elements(By.CSS_SELECTOR,
                    "button[name='action_pay_installment'], "
                    "button[name='action_record_payment'], "
                    "button[name='action_register_payment']")
                if pay_buttons:
                    for btn in pay_buttons:
                        if btn.is_displayed():
                            self.driver.execute_script(
                                "arguments[0].scrollIntoView({block: 'center'});", btn)
                            time.sleep(0.3)
                            btn.click()
                            time.sleep(2)
                            self.screenshot("05_record_payment_wizard")
                            # Close wizard
                            self.close_modal()
                            break
                else:
                    logger.info("  No payment buttons found on schedule line")
                    self.screenshot("05_schedule_line_buttons")
            except Exception as e:
                logger.warning(f"  Could not open payment wizard: {e}")
        else:
            logger.info("  No pending payments to test")

    def test_05_upfront_payments_list(self):
        """Navigate to Upfront Payments."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Upfront Payments")
        time.sleep(2)
        self.screenshot("05_upfront_payments_list")

    def test_06_payment_receipts_list(self):
        """Navigate to Payment Receipts."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Payment Receipts")
        time.sleep(2)
        self.screenshot("05_payment_receipts_list")
        rows = self.get_list_row_count()
        logger.info(f"  Payment receipts: {rows}")

    def test_07_payment_refunds_list(self):
        """Navigate to Payment Refunds."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Payment Refunds")
        time.sleep(2)
        self.screenshot("05_payment_refunds_list")

    def test_08_overdue_payments(self):
        """Navigate to Overdue Payments."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Overdue Payments")
        time.sleep(2)
        self.screenshot("05_overdue_payments")
        rows = self.get_list_row_count()
        logger.info(f"  Overdue payments: {rows}")


if __name__ == "__main__":
    unittest.main()
