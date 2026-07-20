# -*- coding: utf-8 -*-
"""Test 03: Commission Configuration — Config, Rates (Hierarchy, Designation, Product, Group)"""

import unittest
import time
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from test_config import BaseTestCase, logger, EXPLICIT_WAIT


class TestCommissionConfig(BaseTestCase):
    """Test commission configuration and rate pages."""

    def test_01_commission_dashboard(self):
        """Navigate to Commission Dashboard."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Dashboard")
        time.sleep(2)
        self.screenshot("03_commission_dashboard")

    def test_02_job_commission_setup(self):
        """Navigate to Job Commission Setup."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Job Commission Setup")
        time.sleep(2)
        self.screenshot("03_job_commission_setup")

    def test_03_hierarchy_rates_list(self):
        """Navigate to Hierarchy Rates."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Hierarchy Rates")
        time.sleep(2)
        self.screenshot("03_hierarchy_rates_list")
        rows = self.get_list_row_count()
        logger.info(f"  Hierarchy rates count: {rows}")

    def test_04_hierarchy_rate_form(self):
        """Open a hierarchy rate record."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Hierarchy Rates")
        time.sleep(1)
        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)
            self.screenshot("03_hierarchy_rate_form")
        else:
            logger.info("  No hierarchy rates found")

    def test_05_designation_rates_list(self):
        """Navigate to Designation Rates."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Designation Rates")
        time.sleep(2)
        self.screenshot("03_designation_rates_list")
        rows = self.get_list_row_count()
        logger.info(f"  Designation rates count: {rows}")

    def test_06_designation_rate_form(self):
        """Open a designation rate record."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Designation Rates")
        time.sleep(1)
        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)
            self.screenshot("03_designation_rate_form")
        else:
            logger.info("  No designation rates found")

    def test_07_product_rates_list(self):
        """Navigate to Product Rates."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Product Rates")
        time.sleep(2)
        self.screenshot("03_product_rates_list")
        rows = self.get_list_row_count()
        logger.info(f"  Product rates count: {rows}")

    def test_08_product_rate_form(self):
        """Open a product rate record."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Product Rates")
        time.sleep(1)
        if self.get_list_row_count() > 0:
            self.click_list_row(0)
            time.sleep(1)
            self.screenshot("03_product_rate_form")
        else:
            logger.info("  No product rates found")

    def test_09_category_rates_list(self):
        """Navigate to Category Rates."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Category Rates")
        time.sleep(2)
        self.screenshot("03_category_rates_list")

    def test_10_group_rates_list(self):
        """Navigate to Group Rates."""
        self.ensure_logged_in()
        self.navigate_to_menu("Installment", "Commission", "Group Rates")
        time.sleep(2)
        self.screenshot("03_group_rates_list")
        rows = self.get_list_row_count()
        logger.info(f"  Group rates count: {rows}")


if __name__ == "__main__":
    unittest.main()
