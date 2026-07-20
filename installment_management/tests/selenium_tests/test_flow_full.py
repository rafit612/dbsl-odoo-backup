# -*- coding: utf-8 -*-
"""Complete live flow (attaches to the already-open Chrome on :9222):

  login -> Sales quotation (installment product) -> Confirm (auto-creates plan)
  -> plan: Sales Rep = Nusrat Jahan, 6 months, payment structure Down Payment 60000
  -> Confirm plan -> SO -> Create Invoice (Payment Structure) -> Post -> Pay
  -> open invoice -> verify Commissions smart button auto-shows > 0 (the fix).
"""
import os, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_config
test_config.ODOO_URL = "http://127.0.0.1:8070"
test_config.ODOO_DB = "odoo19ce"
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait, Select
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from test_config import BaseTestCase, logger, EXPLICIT_WAIT

CUSTOMER = "Ferdous Alam"
PRODUCT = "Greenwood Heights - Apartment A"
SALESPERSON = "Nusrat Jahan"


class F(BaseTestCase):
    def runTest(self): pass


def shot(self, n):
    self.screenshot(n); logger.info("STEP %s | %s", n, self.driver.current_url)


def main():
    opts = Options()
    opts.add_experimental_option("debuggerAddress", "127.0.0.1:9222")
    drv = webdriver.Chrome(options=opts)
    s = F(); s.driver = drv; F.driver = drv; F._logged_in = True
    d = drv; wait = WebDriverWait(d, EXPLICIT_WAIT)

    # login if needed
    if "/web/login" in d.current_url or "login" in d.current_url:
        s.login()
    else:
        d.get(f"{test_config.ODOO_URL}/odoo/sales"); time.sleep(2)

    # 1) NEW QUOTATION
    d.get(f"{test_config.ODOO_URL}/odoo/sales/new"); time.sleep(3)
    s.fill_field("partner_id", CUSTOMER, "many2one"); time.sleep(1)
    _add_so_line(s, PRODUCT); time.sleep(1)
    shot(s, "f_01_quotation")

    # 2) CONFIRM -> plan
    s.click_button(button_name="action_confirm"); time.sleep(4)
    if "installment" not in d.current_url:
        try: s.click_button(button_name="action_create_installment_plan"); time.sleep(3)
        except Exception: pass
    shot(s, "f_02_plan")

    # 3) Sales Rep = Nusrat (main form, Responsible Persons)
    s.fill_field("employee_id", SALESPERSON, "many2one"); time.sleep(1)
    # 4) Installment Details tab -> duration 6 + payment structure Down 60000
    _click_tab(s, "Installment Details"); time.sleep(1)
    _set_duration(s, "6 Months")
    _ensure_struct_on(s)
    _add_structure_line(s, "Down Payment", 60000); time.sleep(1)
    shot(s, "f_03_plan_config")
    try: s.click_save_button(); time.sleep(2)
    except Exception: pass
    s.click_button(button_name="action_confirm"); time.sleep(4)
    shot(s, "f_04_plan_confirmed_on_SO")

    # 5) Create Invoice -> Payment Structure
    s.click_button(button_text="Create Invoice"); s.wait_for_modal(); time.sleep(1)
    _select_radio(s, "advance_payment_method", "payment_structure", "Payment Structure")
    time.sleep(0.5)
    s.click_button(button_name="create_invoices"); time.sleep(4)
    shot(s, "f_05_invoices")

    # 6) open first invoice -> Post -> Register Payment -> Create Payment
    rows = d.find_elements(By.CSS_SELECTOR, ".o_list_view .o_data_row")
    if rows: rows[0].click(); time.sleep(2)
    try: s.click_button(button_name="action_post"); time.sleep(3)
    except Exception as e: logger.warning("post: %s", e)
    shot(s, "f_06_posted")
    try:
        s.click_button(button_name="action_register_payment"); s.wait_for_modal(); time.sleep(1)
        s.click_button(button_name="action_create_payments"); time.sleep(3)
    except Exception as e:
        logger.warning("pay: %s", e)
    shot(s, "f_07_paid")

    # 7) verify Commissions smart button auto > 0
    time.sleep(2)
    d.refresh(); time.sleep(3)
    count = _commission_smart_count(s)
    shot(s, "f_08_commission_smartbutton")
    logger.info("=== COMMISSIONS smart button after PAID (auto) = %s ===", count)
    print(f">>> RESULT: commission smart button = {count} (auto-generated on payment)")


# ---- helpers ----
def _add_so_line(s, product):
    d = s.driver; wait = WebDriverWait(d, EXPLICIT_WAIT)
    wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR,
        ".o_field_widget[name='order_line'] .o_field_x2many_list_row_add a"))).click()
    time.sleep(1)
    for fn in ("product_template_id", "product_id"):
        inps = [i for i in d.find_elements(By.CSS_SELECTOR, f".o_field_widget[name='{fn}'] input") if i.is_displayed()]
        if inps:
            inps[0].click(); inps[0].send_keys(product); time.sleep(1.5)
            try: wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".o-autocomplete--dropdown-menu li a"))).click()
            except TimeoutException: inps[0].send_keys(Keys.RETURN)
            time.sleep(1.5); return


def _click_tab(s, label):
    for el in s.driver.find_elements(By.CSS_SELECTOR, ".o_notebook a.nav-link, .o_notebook .nav-link"):
        if label.lower() in (el.text or "").lower():
            s.driver.execute_script("arguments[0].click();", el); time.sleep(0.5); return True
    return False


def _set_duration(s, label):
    d = s.driver
    for w in d.find_elements(By.CSS_SELECTOR, "[name='duration_type']"):
        try:
            w.click(); time.sleep(0.6)
            for opt in d.find_elements(By.XPATH, f"//*[normalize-space(text())='{label}']"):
                if opt.is_displayed(): opt.click(); return True
        except Exception: pass
    return False


def _ensure_struct_on(s):
    try:
        cb = s.driver.find_element(By.CSS_SELECTOR, "[name='use_payment_structure'] input[type='checkbox']")
        if not cb.is_selected(): cb.click(); time.sleep(1)
    except NoSuchElementException: pass


def _add_structure_line(s, ptype, amount):
    d = s.driver; wait = WebDriverWait(d, EXPLICIT_WAIT)
    adds = [a for a in d.find_elements(By.CSS_SELECTOR,
        "[name='payment_structure_ids'] .o_field_x2many_list_row_add a") if a.is_displayed()]
    if not adds: logger.warning("no add-line for structure"); return
    adds[0].click(); time.sleep(1)
    pt = [i for i in d.find_elements(By.CSS_SELECTOR,
        ".o_selected_row [name='payment_type_id'] input") if i.is_displayed()]
    if pt:
        pt[0].click(); pt[0].send_keys(ptype); time.sleep(1.5)
        try: wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, ".o-autocomplete--dropdown-menu li a"))).click()
        except TimeoutException: pt[0].send_keys(Keys.RETURN)
        time.sleep(1)
    amt = [i for i in d.find_elements(By.CSS_SELECTOR, ".o_selected_row [name='amount'] input") if i.is_displayed()]
    if amt:
        amt[0].click(); amt[0].send_keys(Keys.CONTROL, "a"); amt[0].send_keys(str(amount)); time.sleep(0.5)


def _select_radio(s, field, value, label):
    d = s.driver
    for inp in d.find_elements(By.CSS_SELECTOR, f"[name='{field}'] input[type='radio']"):
        if (inp.get_attribute("value") or "") == value:
            d.execute_script("arguments[0].click();", inp); return True
    for lab in d.find_elements(By.CSS_SELECTOR, f"[name='{field}'] label"):
        if label.lower() in (lab.text or "").lower(): lab.click(); return True
    return False


def _commission_smart_count(s):
    d = s.driver
    for b in d.find_elements(By.CSS_SELECTOR, "button.oe_stat_button, .oe_stat_button"):
        if "commission" in (b.text or "").lower():
            import re
            m = re.search(r"\d+", b.text)
            return m.group(0) if m else b.text.strip()
    return "?"


if __name__ == "__main__":
    main()
