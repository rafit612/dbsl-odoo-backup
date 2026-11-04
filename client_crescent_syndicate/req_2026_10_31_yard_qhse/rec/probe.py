import json
from playwright.sync_api import sync_playwright
S=json.load(open('seed.json'))
BASE='http://127.0.0.1:8069'
with sync_playwright() as p:
    b=p.chromium.launch(channel='chrome',headless=True); page=b.new_context(viewport={'width':1440,'height':900},timezone_id='Asia/Karachi').new_page()
    page.goto(BASE+'/web/login'); page.fill('input[name=login]','admin'); page.fill('input[name=password]','admin'); page.click('form.oe_login_form button[type=submit]'); page.wait_for_url('**/odoo**',timeout=120000)
    page.goto(BASE+f'/odoo/action-dev_garage_management.action_machine_repair_request_1/{S["card"]}'); page.wait_for_selector('.o_form_view'); page.wait_for_timeout(1500)
    page.locator('button[name=action_assign_request]').first.click(); page.wait_for_timeout(2500)
    page.screenshot(path='p.png')
    print(page.locator('.o_notification, .modal-body, .o_field_invalid').all_inner_texts()[:6], page.locator('.o_field_invalid').evaluate_all("e=>e.map(x=>x.getAttribute('name'))"))
    b.close()
