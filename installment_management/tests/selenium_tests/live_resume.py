# -*- coding: utf-8 -*-
"""Resume-friendly Selenium runner that ATTACHES to an already-open Chrome
(launched with --remote-debugging-port=9222) and runs ONE phase at a time.

It never quits the driver, so the browser stays open between calls and we
resume from wherever the page currently is.

Usage:
    python live_resume.py <phase> [arg]
phases: login | openso <NAME> | invoice_structure | pay | installments
        | pay_first | commission | shot <name>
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
from test_config import BaseTestCase, logger, EXPLICIT_WAIT


class Live(BaseTestCase):
    def runTest(self):
        pass


def attach():
    opts = Options()
    opts.add_experimental_option("debuggerAddress", "127.0.0.1:9222")
    drv = webdriver.Chrome(options=opts)
    L = Live()
    L.driver = drv
    Live.driver = drv
    Live._logged_in = True
    return L


def shot(L, name):
    L.screenshot(name)
    logger.info("SHOT %s | url=%s", name, L.driver.current_url)


# ---------- phases ----------
def login(L):
    d = L.driver
    if "/web/login" in d.current_url or "login" in d.current_url:
        try:
            d.find_element(By.ID, "login").clear()
            d.find_element(By.ID, "login").send_keys("admin")
            d.find_element(By.ID, "password").clear()
            d.find_element(By.ID, "password").send_keys("admin")
            d.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
            time.sleep(4)
        except Exception as e:
            logger.warning("login: %s", e)
    logger.info("after login url=%s", d.current_url)


def openso(L, name):
    d = L.driver
    d.get(f"{test_config.ODOO_URL}/odoo/sales")
    time.sleep(3)
    # use the search box
    try:
        sb = WebDriverWait(d, EXPLICIT_WAIT).until(EC.element_to_be_clickable((
            By.CSS_SELECTOR, ".o_searchview input, input.o_searchview_input")))
        sb.click(); sb.send_keys(name); time.sleep(1); sb.send_keys(Keys.RETURN)
        time.sleep(2)
    except Exception as e:
        logger.warning("search: %s", e)
    # open first row
    rows = d.find_elements(By.CSS_SELECTOR, ".o_data_row")
    if rows:
        rows[0].click(); time.sleep(2)
    logger.info("opened SO; url=%s", d.current_url)


def _select_radio(L, field, value, label):
    d = L.driver
    for inp in d.find_elements(By.CSS_SELECTOR, f"[name='{field}'] input[type='radio']"):
        if (inp.get_attribute("value") or "") == value:
            d.execute_script("arguments[0].click();", inp); logger.info("radio by value"); return True
    for lab in d.find_elements(By.CSS_SELECTOR, f"[name='{field}'] label, [name='{field}'] .o_radio_item"):
        if label.lower() in (lab.text or "").lower():
            lab.click(); logger.info("radio by label"); return True
    logger.warning("radio not found %s=%s", field, value); return False


def invoice_structure(L):
    d = L.driver
    L.click_button(button_text="Create Invoice")
    L.wait_for_modal(); time.sleep(1)
    shot(L, "r_invoice_wizard")
    _select_radio(L, "advance_payment_method", "payment_structure", "Payment Structure")
    time.sleep(0.5)
    L.click_button(button_name="create_invoices")
    time.sleep(4)
    shot(L, "r_structure_created")


def installments(L):
    d = L.driver
    L.click_button(button_text="Create Monthly Installment Invoices")
    time.sleep(4)
    shot(L, "r_installments_created")


def pay(L, only_first=False):
    """Post the currently shown invoice (or first in a list) and register payment."""
    d = L.driver
    # If a LIST is shown, open the first invoice row to get the form view
    list_rows = d.find_elements(By.CSS_SELECTOR, ".o_list_view .o_data_row")
    if list_rows:
        d.execute_script("arguments[0].scrollIntoView({block:'center'});", list_rows[0])
        list_rows[0].click(); time.sleep(2)
    shot(L, "r_invoice_open")
    # Confirm / post
    for nm in ("action_post",):
        try:
            L.click_button(button_name=nm); time.sleep(3); logger.info("posted"); break
        except Exception:
            pass
    shot(L, "r_invoice_posted")
    # Register Payment
    try:
        L.click_button(button_name="action_register_payment"); time.sleep(2)
        L.wait_for_modal(); time.sleep(1)
        shot(L, "r_payment_wizard")
        # create payment button in wizard
        for nm in ("action_create_payments",):
            try:
                L.click_button(button_name=nm); time.sleep(3); logger.info("payment created"); break
            except Exception:
                pass
        shot(L, "r_paid")
    except Exception as e:
        logger.warning("register payment: %s", e); shot(L, "r_pay_err")


def commission(L):
    d = L.driver
    # Try the Installment app commissions menu via URL search; fallback: report count via list
    d.get(f"{test_config.ODOO_URL}/odoo/action-installment_management.action_commission_record")
    time.sleep(3)
    shot(L, "r_commissions")
    rows = d.find_elements(By.CSS_SELECTOR, ".o_data_row")
    logger.info("=== COMMISSION RECORDS visible: %s ===", len(rows))


PHASES = {
    "login": login, "openso": openso, "invoice_structure": invoice_structure,
    "installments": installments, "pay": pay,
    "pay_first": lambda L: pay(L, only_first=True),
    "commission": commission,
    "shot": lambda L, n="adhoc": shot(L, n),
}

if __name__ == "__main__":
    phase = sys.argv[1] if len(sys.argv) > 1 else "shot"
    arg = sys.argv[2] if len(sys.argv) > 2 else None
    L = attach()
    fn = PHASES.get(phase)
    if not fn:
        print("unknown phase", phase); sys.exit(1)
    if arg is not None:
        fn(L, arg)
    else:
        fn(L)
    print(f">>> phase '{phase}' done; browser left OPEN at {L.driver.current_url}")
