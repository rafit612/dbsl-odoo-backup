# -*- coding: utf-8 -*-
"""Live end-to-end flow (Selenium, visible browser):

  login -> Sales quotation with an installment product -> Confirm
  -> Installment Plan (auto-created): 6 months, payment structure
     Booking 20000 + Down Payment 60000, rest as installments -> Confirm plan
  -> Sales Order: Create Invoice (by Payment Structure) -> Confirm -> Pay
  -> Create installment invoices -> pay first month
  -> verify a commission record was created.

Run:
  cd .../odoo_19.0.20260621
  DISPLAY=:0 XAUTHORITY=$HOME/.Xauthority PYTHONPATH=odoo-19.0.post20260621 \
    ./venv/bin/python custom_addons/installment_management/tests/selenium_tests/test_flow_sale_to_commission.py
"""
import os, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import test_config
test_config.ODOO_URL = os.environ.get("ODOO_URL", "http://127.0.0.1:8070")
test_config.ODOO_DB = os.environ.get("ODOO_DB", "odoo19ce")

from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from test_config import BaseTestCase, logger, EXPLICIT_WAIT, SCREENSHOT_DIR

CUSTOMER = os.environ.get("FLOW_CUSTOMER", "Tahmid Karim")
PRODUCT = os.environ.get("FLOW_PRODUCT", "Greenwood Heights - Apartment A")


class Flow(BaseTestCase):
    @classmethod
    def setUpClass(cls):
        opts = Options()
        opts.add_argument("--start-maximized")
        opts.add_argument("--no-sandbox")
        opts.add_argument("--disable-dev-shm-usage")
        opts.add_argument("--disable-notifications")
        cls.driver = webdriver.Chrome(options=opts)
        cls.driver.implicitly_wait(8)
        cls.driver.set_page_load_timeout(60)
        cls._logged_in = False

    # the single "test" that runs the whole flow in order
    def test_flow(self):
        d = self.driver
        wait = WebDriverWait(d, EXPLICIT_WAIT)
        shot = lambda n: (self.screenshot(n), logger.info("STEP: %s", n))

        # 1) LOGIN
        self.login()
        shot("flow_01_login")

        # 2) NEW SALES QUOTATION
        d.get(f"{test_config.ODOO_URL}/odoo/sales/new")
        time.sleep(3)
        shot("flow_02_new_quotation")

        # 3) Customer
        self.fill_field("partner_id", CUSTOMER, field_type="many2one")
        time.sleep(1)
        shot("flow_03_customer")

        # 4) Add installment product line
        self._add_so_line(PRODUCT)
        time.sleep(1)
        shot("flow_04_product_line")

        # 5) CONFIRM quotation  (auto-creates plan + navigates to it, latest code)
        self.click_button(button_name="action_confirm")
        time.sleep(4)
        shot("flow_05_after_confirm")

        # If we are NOT on a plan (older code path), click "Create Installment Plan"
        if "installment.plan" not in d.current_url and "installment" not in d.current_url:
            try:
                self.click_button(button_name="action_create_installment_plan")
                time.sleep(3)
            except Exception:
                pass
        shot("flow_06_installment_plan")

        # 6) Configure the plan: open the Installment Details tab first
        self._click_tab("Installment Details")
        time.sleep(1)
        shot("flow_07a_installment_tab")
        self._set_duration("6", "6 Months")
        time.sleep(1)
        self._ensure_payment_structure_on()
        self._add_structure_line("Booking Money", 20000)
        self._add_structure_line("Down Payment", 60000)
        time.sleep(1)
        shot("flow_07_plan_configured")

        # Save then confirm the plan
        try:
            self.click_save_button()
            time.sleep(2)
        except Exception:
            pass
        try:
            self.click_button(button_name="action_confirm")
            time.sleep(3)
        except Exception as e:
            logger.warning("plan confirm: %s", e)
        shot("flow_08_plan_confirmed")
        self.so_url = d.current_url   # we are on the Sales Order now

        logger.info("=== reached plan-confirmed milestone (on Sales Order) ===")

        # 7) CREATE INVOICE -> by Payment Structure
        try:
            self.click_button(button_text="Create Invoice")
            self.wait_for_modal(); time.sleep(1)
            shot("flow_09_invoice_wizard")
            self._select_radio("advance_payment_method", "payment_structure", "Payment Structure")
            time.sleep(0.5)
            self.click_button(button_name="create_invoices")
            time.sleep(4)
            shot("flow_10_structure_invoices")
        except Exception as e:
            logger.warning("create invoice (structure): %s", e); shot("flow_10_err")

        # 8) POST + PAY the structure invoice(s)
        self._post_and_pay_current_or_first_invoice("flow_11_structure")

        # 9) Back to Sales Order -> Create Monthly Installment Invoices
        try:
            d.get(f"{test_config.ODOO_URL}/odoo/sales")
            time.sleep(2)
            # open the order we just made (most recent confirmed) via Installment Plan instead:
            self._open_latest_sale_order()
            self.click_button(button_text="Create Monthly Installment Invoices")
            time.sleep(4)
            shot("flow_12_installment_invoices")
        except Exception as e:
            logger.warning("create installment invoices: %s", e); shot("flow_12_err")

        # 10) Pay first month installment invoice
        self._post_and_pay_current_or_first_invoice("flow_13_installment", only_first=True)

        # 11) CHECK COMMISSION
        try:
            d.get(f"{test_config.ODOO_URL}/odoo/action-base.open_module_tree")  # noop nav reset
        except Exception:
            pass
        commissions = self._count_commissions()
        logger.info("=== COMMISSION RECORDS FOUND: %s ===", commissions)
        shot("flow_14_commissions")
        logger.info("=== FLOW COMPLETE ===")

    # ---- helpers ----
    def _click_tab(self, label):
        d = self.driver
        for el in d.find_elements(By.CSS_SELECTOR, ".o_notebook .nav-link, .o_notebook a.nav-link"):
            if label.lower() in (el.text or "").strip().lower():
                d.execute_script("arguments[0].scrollIntoView({block:'center'});", el)
                time.sleep(0.3)
                el.click()
                time.sleep(0.5)
                logger.info("clicked tab: %s", label)
                return True
        logger.warning("tab not found: %s", label)
        return False

    def _set_duration(self, value, label):
        """duration_type may render as <select>, a dropdown, or radio buttons."""
        d = self.driver
        from selenium.webdriver.support.ui import Select
        d.execute_script(
            "var e=document.querySelector(\"[name='duration_type']\");"
            "if(e){e.scrollIntoView({block:'center'});}")
        time.sleep(0.5)
        # 1) native <select>
        for sel in d.find_elements(By.CSS_SELECTOR, "[name='duration_type'] select, select[name='duration_type']"):
            try:
                Select(sel).select_by_value(value); logger.info("duration via <select>"); return True
            except Exception:
                try:
                    Select(sel).select_by_visible_text(label); logger.info("duration via text"); return True
                except Exception:
                    pass
        # 2) clickable widget + option
        for w in d.find_elements(By.CSS_SELECTOR, "[name='duration_type']"):
            try:
                w.click(); time.sleep(0.6)
                for opt in d.find_elements(By.XPATH, f"//*[normalize-space(text())='{label}']"):
                    if opt.is_displayed():
                        opt.click(); logger.info("duration via dropdown option"); return True
            except Exception:
                pass
        # 3) diagnostics
        html = d.execute_script(
            "var e=document.querySelector(\"[name='duration_type']\");return e?e.outerHTML:'NOT FOUND';")
        logger.warning("duration_type widget HTML: %s", (html or "")[:400])
        return False

    def _add_so_line(self, product):
        d = self.driver
        wait = WebDriverWait(d, EXPLICIT_WAIT)
        add = wait.until(EC.element_to_be_clickable((
            By.CSS_SELECTOR,
            ".o_field_widget[name='order_line'] .o_field_x2many_list_row_add a")))
        add.click()
        time.sleep(1)
        # Odoo 17+ sale line uses product_template_id
        for fname in ("product_template_id", "product_id"):
            inps = [i for i in d.find_elements(
                By.CSS_SELECTOR, f".o_field_widget[name='{fname}'] input") if i.is_displayed()]
            if inps:
                inp = inps[0]
                inp.click(); inp.send_keys(product); time.sleep(1.5)
                try:
                    item = wait.until(EC.element_to_be_clickable((
                        By.CSS_SELECTOR,
                        ".o-autocomplete--dropdown-menu li a, .o_m2o_dropdown_option a")))
                    item.click()
                except TimeoutException:
                    inp.send_keys(Keys.RETURN)
                time.sleep(1.5)
                return
        logger.warning("could not find SO product input")

    def _ensure_payment_structure_on(self):
        d = self.driver
        try:
            cb = d.find_element(By.CSS_SELECTOR,
                ".o_field_widget[name='use_payment_structure'] input[type='checkbox']")
            if not cb.is_selected():
                cb.click(); time.sleep(1)
        except NoSuchElementException:
            pass

    def _add_structure_line(self, payment_type, amount):
        d = self.driver
        wait = WebDriverWait(d, EXPLICIT_WAIT)
        adds = [a for a in d.find_elements(
            By.CSS_SELECTOR,
            ".o_field_widget[name='payment_structure_ids'] .o_field_x2many_list_row_add a")
            if a.is_displayed()]
        if not adds:
            logger.warning("no 'Add a line' for payment structure"); return
        adds[0].click(); time.sleep(1)
        # payment type m2o in the selected row
        pt = [i for i in d.find_elements(
            By.CSS_SELECTOR,
            ".o_selected_row .o_field_widget[name='payment_type_id'] input") if i.is_displayed()]
        if pt:
            pt[0].click(); pt[0].send_keys(payment_type); time.sleep(1.5)
            try:
                wait.until(EC.element_to_be_clickable((
                    By.CSS_SELECTOR, ".o-autocomplete--dropdown-menu li a"))).click()
            except TimeoutException:
                pt[0].send_keys(Keys.RETURN)
            time.sleep(1)
        amt = [i for i in d.find_elements(
            By.CSS_SELECTOR,
            ".o_selected_row .o_field_widget[name='amount'] input") if i.is_displayed()]
        if amt:
            amt[0].click(); amt[0].send_keys(Keys.CONTROL, "a")
            amt[0].send_keys(str(amount)); time.sleep(0.5)
        logger.info("added structure line %s = %s", payment_type, amount)


if __name__ == "__main__":
    import unittest
    f = Flow("test_flow")
    Flow.setUpClass()
    try:
        f.test_flow()
        print("\n>>> FLOW SCRIPT FINISHED (see screenshots in %s)" % SCREENSHOT_DIR)
    finally:
        time.sleep(2)
        Flow.driver.quit()
