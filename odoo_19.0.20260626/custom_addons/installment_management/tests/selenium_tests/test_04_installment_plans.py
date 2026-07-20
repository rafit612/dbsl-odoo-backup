# -*- coding: utf-8 -*-
"""Test 04: Installment Plans — Create, Confirm, Payment Structure, Schedule Lines"""

import unittest
import time
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from test_config import BaseTestCase, logger, EXPLICIT_WAIT


class TestInstallmentPlans(BaseTestCase):
    """Test installment plan creation and lifecycle."""

    def test_01_all_plans_list(self):
        """Navigate to All Plans list view."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Installment Plans", "All Plans")
        time.sleep(2)
        self.screenshot("04_all_plans_list")
        rows = self.get_list_row_count()
        logger.info(f"  Existing plans count: {rows}")

    def test_02_create_plan_form(self):
        """Create a new installment plan."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Installment Plans", "All Plans")
        time.sleep(1)

        # Click New/Create
        self.click_create_button()
        time.sleep(1)

        # Fill Customer
        self.fill_field("partner_id", "Ahmed Rahman", field_type="many2one")
        time.sleep(1)

        # Fill Employee
        self.fill_field("employee_id", "Rahim Uddin", field_type="many2one")
        time.sleep(1)

        # Set duration to 12 months
        self.fill_field("duration_type", "12", field_type="selection")
        time.sleep(0.5)

        # Add product line
        self._add_product_line("Luxury Apartment A-101")
        time.sleep(1)

        self.screenshot("04_plan_create_form")

    def test_03_plan_payment_structure(self):
        """Check payment structure toggle on plan form."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Installment Plans", "All Plans")
        time.sleep(1)

        # Open first plan or create one
        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)
        else:
            logger.info("  No plans found, skipping payment structure test")
            return

        # Screenshot with payment structure section
        self.screenshot("04_plan_payment_structure_on")

        # Check for payment structure section
        try:
            ps_section = self.driver.find_elements(By.CSS_SELECTOR,
                ".o_field_widget[name='payment_structure_ids'], "
                ".o_field_widget[name='use_payment_structure']")
            if ps_section:
                logger.info("  Payment structure section found")
            self.screenshot("04_plan_upfront_structure")
        except Exception:
            pass

    def test_04_confirm_plan(self):
        """Confirm a draft plan."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Installment Plans", "Draft Plans")
        time.sleep(2)
        self.screenshot("04_draft_plans_view")

        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)

            # Try to click Confirm button
            try:
                self.click_button(button_name="action_confirm")
                time.sleep(2)
                self.screenshot("04_plan_confirmed")
                logger.info("  Plan confirmed successfully")
            except Exception as e:
                logger.warning(f"  Could not confirm plan: {e}")
                self.screenshot("04_plan_confirm_attempt")
        else:
            logger.info("  No draft plans to confirm")

    def test_05_schedule_lines(self):
        """Check schedule lines on a confirmed plan."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Installment Plans", "Confirmed Plans")
        time.sleep(2)
        self.screenshot("04_confirmed_plans_view")

        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)

            # Scroll down to see schedule lines
            self.driver.execute_script("window.scrollTo(0, document.body.scrollHeight / 2);")
            time.sleep(1)
            self.screenshot("04_plan_schedule_lines")

            # Check for schedule lines
            schedule_lines = self.driver.find_elements(By.CSS_SELECTOR,
                ".o_field_widget[name='schedule_ids'] .o_data_row, "
                ".o_field_widget[name='installment_schedule_ids'] .o_data_row")
            logger.info(f"  Schedule lines found: {len(schedule_lines)}")
        else:
            logger.info("  No confirmed plans found")

    def test_06_booking_records(self):
        """Navigate to Booking Records."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Installment Plans", "Booking Records")
        time.sleep(2)
        self.screenshot("04_booking_records_view")

    # ─── Helper ──────────────────────────────────────────────────────────

    def _add_product_line(self, product_name):
        """Add a product line to the plan form."""
        d = self.driver
        wait = WebDriverWait(d, EXPLICIT_WAIT)

        try:
            # Find the product lines tab/section and click "Add a line"
            add_line = d.find_elements(By.CSS_SELECTOR,
                ".o_field_widget[name='product_line_ids'] .o_field_x2many_list_row_add a, "
                ".o_field_widget[name='product_line_ids'] td.o_field_x2many_list_row_add a")
            if add_line:
                add_line[0].click()
                time.sleep(1)

                # Fill product in the new line
                product_inputs = d.find_elements(By.CSS_SELECTOR,
                    ".o_field_widget[name='product_line_ids'] .o_selected_row "
                    ".o_field_widget[name='product_id'] input, "
                    ".o_field_widget[name='product_id'] input")
                if product_inputs:
                    # Find the one in the editable row
                    for inp in product_inputs:
                        if inp.is_displayed():
                            inp.click()
                            inp.clear()
                            inp.send_keys(product_name)
                            time.sleep(1)
                            # Select from dropdown
                            try:
                                dropdown = wait.until(EC.element_to_be_clickable((
                                    By.CSS_SELECTOR,
                                    ".o-autocomplete--dropdown-menu .o-autocomplete--dropdown-item a, "
                                    "ul.o-autocomplete--dropdown-menu li a"
                                )))
                                dropdown.click()
                            except TimeoutException:
                                inp.send_keys(Keys.RETURN)
                            time.sleep(1)
                            break
                logger.info(f"  Added product line: {product_name}")
            else:
                logger.warning("  Could not find 'Add a line' button")
        except Exception as e:
            logger.warning(f"  Error adding product line: {e}")


if __name__ == "__main__":
    unittest.main()
